<#
  星露谷 Mod 汉化工具 · NPC 名单改中文
  ------------------------------------------------------------------
  作用：GMCM 里 NPC 选项显示的是内部 ID（Abigail、Alex…）时，把「显示名」
        改成游戏自身的中文本地化名（阿比盖尔、亚历克斯…）。
  原理：只重写 GMCM 里那个「取显示名」的小 getter 的方法体，让它先按内部 ID
        向游戏要 NPC，用 npc.displayName；要不到再退回原值。其它 IL 一律不动。

  用法：
    powershell dll_npc_name.ps1 -Action check   -Dll "…\NPCMapLocations.dll"
    powershell dll_npc_name.ps1 -Action patch   -Dll "…\NPCMapLocations.dll"
    powershell dll_npc_name.ps1 -Action restore -Dll "…\NPCMapLocations.dll"

  游戏目录可用 -GameDir 指定；不指定时依次读环境变量 STARDEW_DIR、STARDEW_MODS，
  再扫各盘常见 Steam 安装位置。全程不含任何个人目录。
#>
param(
    [ValidateSet('check', 'patch', 'restore')]
    [string]$Action = 'check',
    [string]$GameDir = '',
    [string]$Dll = ''
)

$ErrorActionPreference = 'Stop'

function Find-GameDir {
    param([string]$Given)
    $cands = @()
    if ($Given) { $cands += $Given }
    foreach ($env in @('STARDEW_DIR', 'STARDEW_MODS', 'SDV_MODS_DIR')) {
        $v = [Environment]::GetEnvironmentVariable($env)
        if ($v) { $cands += $v; $cands += (Split-Path -Path $v -Parent) }
    }
    foreach ($d in @('C', 'D', 'E', 'F', 'G')) {
        foreach ($sub in @(
                ':\Program Files (x86)\Steam\steamapps\common\Stardew Valley',
                ':\Program Files\Steam\steamapps\common\Stardew Valley',
                ':\Steam\steamapps\common\Stardew Valley',
                ':\SteamLibrary\steamapps\common\Stardew Valley')) {
            $cands += ($d + $sub)
        }
    }
    foreach ($c in $cands) {
        if (-not $c) { continue }
        if ((Test-Path -LiteralPath (Join-Path $c 'smapi-internal')) -or
            (Test-Path -LiteralPath (Join-Path $c 'Stardew Valley.exe'))) {
            return (Resolve-Path -LiteralPath $c).Path
        }
    }
    return ''
}

function Find-Cecil {
    param([string]$Root)
    $tries = @()
    if ($Root) { $tries += (Join-Path $Root 'smapi-internal\Mono.Cecil.dll') }
    foreach ($t in $tries) {
        if ($t -and (Test-Path -LiteralPath $t)) { return (Resolve-Path -LiteralPath $t).Path }
    }
    if ($Root) {
        $hit = Get-ChildItem -LiteralPath $Root -Recurse -Filter 'Mono.Cecil.dll' -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($hit) { return $hit.FullName }
    }
    return ''
}

function Find-NpcDll {
    param([string]$Root)
    if (-not $Root) { return '' }
    $mods = Join-Path $Root 'Mods'
    if (-not (Test-Path -LiteralPath $mods)) { return '' }
    $hit = Get-ChildItem -LiteralPath $mods -Recurse -Filter 'NPCMapLocations.dll' -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($hit) { return $hit.FullName }
    return ''
}

# ---------------------------------------------------------------- 定位目标方法
function Get-PatchTarget {
    param($Module)
    $found = @()
    foreach ($t in $Module.GetTypes()) {
        $fInternal = $t.Fields | Where-Object { $_.Name -eq 'internalName' }
        $fDisplay = $t.Fields | Where-Object { $_.Name -eq 'displayName' }
        if (-not $fInternal -or -not $fDisplay) { continue }
        foreach ($m in $t.Methods) {
            if (-not $m.HasBody) { continue }
            if ($m.Parameters.Count -ne 0) { continue }
            if ($m.ReturnType.FullName -ne 'System.String') { continue }
            $ins = @($m.Body.Instructions)
            # 原始形态：ldarg.0 / ldfld displayName / ret
            $raw = ($ins.Count -eq 3 -and $ins[0].OpCode.Code -eq 'Ldarg_0' -and
                $ins[1].OpCode.Code -eq 'Ldfld' -and $ins[2].OpCode.Code -eq 'Ret')
            # 已打过补丁的形态：方法体里已经出现 getCharacterFromName 或 LoadStringReturnNullIfNotFound，
            # 或者已经引用了 internalName 字段（保证可重复执行、可换版本重打）
            $patched = ($ins | Where-Object {
                    $_.Operand -and ($_.Operand.ToString() -match 'getCharacterFromName|LoadStringReturnNullIfNotFound')
                }) -or ($ins | Where-Object {
                    $_.Operand -and ($_.Operand -is [Mono.Cecil.FieldReference]) -and $_.Operand.Name -eq 'internalName'
                })
            if ($raw -or $patched) {
                $found += [pscustomobject]@{
                    Kind      = $(if ($patched) { 'patched' } else { 'raw' })
                    Method    = $m
                    Type      = $t
                    FDisplay  = $fDisplay
                    FInternal = $fInternal
                }
            }
        }
    }
    return $found
}

function Get-TooltipTarget {
    param($NameGetter)
    $hits = @()
    $declClass = $NameGetter.Type
    foreach ($m in $declClass.Methods) {
        if (-not $m.HasBody -or $m -eq $NameGetter.Method) { continue }
        $ins = @($m.Body.Instructions)
        if ($ins.Count -ne 4) { continue }
        if ($ins[0].OpCode.Code -ne 'Ldarg_0') { continue }
        if ($ins[1].OpCode.Code -ne 'Ldfld') { continue }
        if ($ins[1].Operand.Name -ne 'displayName') { continue }
        if ($ins[2].OpCode.Code -ne 'Call' -and $ins[2].OpCode.Code -ne 'Callvirt') { continue }
        if ($ins[3].OpCode.Code -ne 'Ret') { continue }
        if ($ins[2].Operand.Parameters.Count -ne 1) { continue }
        $hits += [pscustomobject]@{ Method = $m; Desc = $ins[2].Operand }
    }
    return $hits
}

# ---------------------------------------------------------------- 主体
function Stop-Friendly([string] $msg) {
    Write-Host ""
    Write-Host "-- $msg" -ForegroundColor Yellow
    Write-Host "-- 什么都没改，退出。" -ForegroundColor Yellow
    exit 2
}

$game = Find-GameDir -Given $GameDir
$cecil = Find-Cecil -Root $game
if (-not $cecil) {
    Stop-Friendly "找不到 Mono.Cecil.dll。请用 -GameDir 指定星露谷根目录（其下应有 smapi-internal\Mono.Cecil.dll）。"
}
if (-not $Dll) {
    $Dll = Find-NpcDll -Root $game
    if (-not $Dll) {
        Stop-Friendly "没指定 -Dll，也没在游戏目录下找到 NPCMapLocations.dll。请用 -Dll 指定目标 dll。"
    }
}
if (-not (Test-Path -LiteralPath $Dll)) { Stop-Friendly "目标 dll 不存在：$Dll" }
$Dll = (Resolve-Path -LiteralPath $Dll).Path
$bak = "$Dll.bak"

Add-Type -Path $cecil

function Open-Module {
    # 必须经 MemoryStream：直接 ReadModule(路径) 会占住文件句柄，Write 时报 being used by another process
    $bytes = [System.IO.File]::ReadAllBytes($Dll)
    $ms = New-Object System.IO.MemoryStream(, $bytes)
    return [Mono.Cecil.ModuleDefinition]::ReadModule($ms)
}

function Test-AlreadyPatched($method) {
    # 打过补丁的 getter 里会出现 ldstr "Strings\NPCNames:"，据此判断，避免重复写盘报"已改"
    foreach ($ins in $method.Body.Instructions) {
        if ($ins.OpCode.Name -eq 'ldstr' -and $ins.Operand -and ("$($ins.Operand)" -like '*NPCNames*')) { return $true }
    }
    return $false
}

function Do-Check {
    $m = Open-Module
    $targets = Get-PatchTarget -Module $m
    if (-not $targets) {
        "-- 文件：$Dll"
        "没找到可改的显示名 getter（该类需同时有 internalName 与 displayName 字段）"
        $m.Dispose(); return
    }
    "-- 文件：$Dll"
    "-- 类型数：$(@($m.GetTypes()).Count)　方法数：$((@($m.GetTypes()) | ForEach-Object { @($_.Methods).Count } | Measure-Object -Sum).Sum)"
    $patched = @($targets | Where-Object { Test-AlreadyPatched $_.Method }).Count
    if ($patched -eq @($targets).Count) {
        "-- 结论：已经是中文版（打过补丁），不用再打。"
    } elseif ($patched -gt 0) {
        "-- 结论：部分已打过（$patched/@($targets).Count），可以再跑 patch 补齐。"
    } else {
        "-- 结论：还是英文版，可以 patch。"
    }
    foreach ($tg in $targets) {
        "-- 目标：$($tg.Type.FullName)::$($tg.Method.Name)　体积 $($tg.Method.Body.CodeSize) B"
        $tg.Method.Body.Instructions | ForEach-Object {
            "   IL_{0:x4} {1,-10} {2}" -f $_.Offset, $_.OpCode.Name, $(if ($_.Operand) { $_.Operand.ToString() } else { '' })
        }
        foreach ($tt in (Get-TooltipTarget -NameGetter $tg)) {
            "-- 说明：$($tt.Method.Name)　体积 $($tt.Method.Body.CodeSize) B"
            $tt.Method.Body.Instructions | ForEach-Object {
                "   IL_{0:x4} {1,-10} {2}" -f $_.Offset, $_.OpCode.Name, $(if ($_.Operand) { $_.Operand.ToString() } else { '' })
            }
        }
    }
    $m.Dispose()
}

function Do-Patch {
    $m = Open-Module
    $targets = Get-PatchTarget -Module $m
    if (-not $targets) { $m.Dispose(); Stop-Friendly "没找到可改的显示名 getter，放弃（未写入）。" }
    $targets = @($targets | Where-Object { -not (Test-AlreadyPatched $_.Method) })
    if ($targets.Count -eq 0) {
        $m.Dispose()
        Write-Host "-- 这个 dll 已经是中文版（全部打过补丁），这次一个字节都没改。" -ForegroundColor Green
        exit 0
    }
    if (-not (Test-Path -LiteralPath $bak)) {
        Copy-Item -LiteralPath $Dll -Destination $bak
        "已备份：$bak"
    }

    # ---- 取/造需要的引用：Game1.content、LoadStringReturnNullIfNotFound、String.Concat
    $stringT = $m.TypeSystem.String
    $game1T = $null
    foreach ($tr in $m.GetTypeReferences()) {
        if ($tr.FullName -eq 'StardewValley.Game1') { $game1T = $tr; break }
    }
    if (-not $game1T) {
        $asmRef = $null
        foreach ($a in $m.AssemblyReferences) { if ($a.Name -eq 'Stardew Valley') { $asmRef = $a; break } }
        if (-not $asmRef) { $m.Dispose(); Stop-Friendly "找不到对 Stardew Valley 程序集的引用，放弃（未写入）。" }
        $game1T = New-Object Mono.Cecil.TypeReference('StardewValley', 'Game1', $asmRef)
    }
    $lcmT = New-Object Mono.Cecil.TypeReference('StardewValley', 'LocalizedContentManager', $m, $game1T.Scope)

    $fContent = New-Object Mono.Cecil.FieldReference('content', $lcmT, $game1T)

    $mrLoad = New-Object Mono.Cecil.MethodReference('LoadStringReturnNullIfNotFound', $stringT, $lcmT)
    $mrLoad.HasThis = $true
    $mrLoad.Parameters.Add((New-Object Mono.Cecil.ParameterDefinition($stringT)))
    $mrLoad = $m.ImportReference($mrLoad)

    $mrConcat = $null
    foreach ($r in $m.GetMemberReferences()) {
        if ($r -is [Mono.Cecil.MethodReference] -and $r.Name -eq 'Concat' -and
            $r.Parameters.Count -eq 2 -and $r.DeclaringType.FullName -eq 'System.String') { $mrConcat = $r; break }
    }
    if (-not $mrConcat) {
        $mrConcat = New-Object Mono.Cecil.MethodReference('Concat', $stringT, $stringT)
        $mrConcat.HasThis = $false
        $mrConcat.Parameters.Add((New-Object Mono.Cecil.ParameterDefinition($stringT)))
        $mrConcat.Parameters.Add((New-Object Mono.Cecil.ParameterDefinition($stringT)))
        $mrConcat = $m.ImportReference($mrConcat)
    }

    $O = [Mono.Cecil.Cil.OpCodes]
    foreach ($tg in $targets) {
        $body = $tg.Method.Body
        $il = $body.GetILProcessor()
        $body.Instructions.Clear(); $body.Variables.Clear(); $body.ExceptionHandlers.Clear(); $body.InitLocals = $false
        $lEnd = $il.Create($O::Nop)
        # 用游戏自己的 NPC 名单（Strings/NPCNames）取中文名：不依赖 NPC 实例，
        # 只在标题界面注册菜单时也能拿到中文；取不到再退回原英文名。
        $steps = @(
            $il.Create($O::Ldsfld, $fContent),
            $il.Create($O::Ldstr, "Strings\NPCNames:"),
            $il.Create($O::Ldarg_0),
            $il.Create($O::Ldfld, $tg.FInternal),
            $il.Create($O::Call, $mrConcat),
            $il.Create($O::Callvirt, $mrLoad),
            $il.Create($O::Dup),
            $il.Create($O::Brtrue, $lEnd),
            $il.Create($O::Pop),
            $il.Create($O::Ldarg_0),
            $il.Create($O::Ldfld, $tg.FDisplay),
            $lEnd,
            $il.Create($O::Ret)
        )
        foreach ($s in $steps) { $il.Append($s) }

        foreach ($tt in (Get-TooltipTarget -NameGetter $tg)) {
            $b2 = $tt.Method.Body
            $il2 = $b2.GetILProcessor()
            $b2.Instructions.Clear(); $b2.Variables.Clear(); $b2.ExceptionHandlers.Clear(); $b2.InitLocals = $false
            foreach ($s in @(
                    $il2.Create($O::Ldarg_0),
                    $il2.Create($O::Call, $tg.Method),
                    $il2.Create($O::Call, $tt.Desc),
                    $il2.Create($O::Ret))) { $il2.Append($s) }
            "已改说明：$($tt.Method.Name)"
        }
        "已改显示名：$($tg.Type.FullName)::$($tg.Method.Name)"
    }

    $m.Write($Dll)
    $m.Dispose()
    "写入完成：$Dll（原文件留在 $bak）"
}

function Do-Restore {
    if (-not (Test-Path -LiteralPath $bak)) { "没有备份文件，无法还原：$bak"; return }
    Copy-Item -LiteralPath $bak -Destination $Dll -Force
    "已还原：$Dll"
}

switch ($Action) {
    'patch' { Do-Patch }
    'check' { Do-Check }
    'restore' { Do-Restore }
}
