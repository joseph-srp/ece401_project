param(
    [string]$RawDir = (Join-Path $PSScriptRoot '..\data\raw'),
    [string]$ProcessedDir = (Join-Path $PSScriptRoot '..\data\processed')
)

$ErrorActionPreference = 'Stop'
$startDate = [datetime]'2022-06-11'
$cutoffDate = [datetime]'2026-06-10'
$sourceCommit = '65d212aac5deec5157071dcf6e9b05fce0223c84'
$sourceBaseUrl = "https://raw.githubusercontent.com/martj42/international_results/$sourceCommit"
$targetSourceNames = @(
    'Netherlands', 'Japan', 'Sweden', 'Tunisia',
    'Portugal', 'Colombia', 'Uzbekistan', 'DR Congo'
)

function Convert-TeamName([string]$Name) {
    if ($Name -eq 'DR Congo') { return 'Congo DR' }
    return $Name
}

function Test-TargetMatch($Row) {
    return ($targetSourceNames -contains $Row.home_team) -or
        ($targetSourceNames -contains $Row.away_team)
}

New-Item -ItemType Directory -Force -Path $ProcessedDir | Out-Null
$rawResultsPath = Join-Path $RawDir 'results.csv'
$rawShootoutsPath = Join-Path $RawDir 'shootouts.csv'
$rawGoalscorersPath = Join-Path $RawDir 'goalscorers.csv'
$rows = Import-Csv -LiteralPath $rawResultsPath

$eligible = @(
    for ($index = 0; $index -lt $rows.Count; $index++) {
        $row = $rows[$index]
        $date = [datetime]::ParseExact($row.date, 'yyyy-MM-dd', $null)
        if ($date -lt $startDate -or $date -gt $cutoffDate -or -not (Test-TargetMatch $row)) {
            continue
        }

        [pscustomobject]@{
            source_row = $index + 2
            date = $row.date
            home_team = Convert-TeamName $row.home_team
            away_team = Convert-TeamName $row.away_team
            home_score = [int]$row.home_score
            away_score = [int]$row.away_score
            tournament = $row.tournament
            city = $row.city
            country = $row.country
            neutral = [bool]::Parse($row.neutral)
            target_home = $targetSourceNames -contains $row.home_team
            target_away = $targetSourceNames -contains $row.away_team
            extra_time_checked = $false
        }
    }
)

$matchPath = Join-Path $ProcessedDir 'selected_team_matches.csv'
$eligible | Export-Csv -LiteralPath $matchPath -NoTypeInformation -Encoding utf8

$teamRecords = @(
    foreach ($match in $eligible) {
        if ($match.target_home) {
            [pscustomobject]@{
                source_row = $match.source_row
                date = $match.date
                team = $match.home_team
                opponent = $match.away_team
                gf = $match.home_score
                ga = $match.away_score
                venue_role = if ($match.neutral) { 'neutral' } else { 'home' }
                neutral = $match.neutral
                tournament = $match.tournament
                extra_time_checked = $false
            }
        }
        if ($match.target_away) {
            [pscustomobject]@{
                source_row = $match.source_row
                date = $match.date
                team = $match.away_team
                opponent = $match.home_team
                gf = $match.away_score
                ga = $match.home_score
                venue_role = if ($match.neutral) { 'neutral' } else { 'away' }
                neutral = $match.neutral
                tournament = $match.tournament
                extra_time_checked = $false
            }
        }
    }
)

$recordPath = Join-Path $ProcessedDir 'selected_team_records.csv'
$teamRecords | Export-Csv -LiteralPath $recordPath -NoTypeInformation -Encoding utf8

$shootouts = Import-Csv -LiteralPath $rawShootoutsPath
$selectedShootouts = @(
    for ($index = 0; $index -lt $shootouts.Count; $index++) {
        $row = $shootouts[$index]
        $date = [datetime]::ParseExact($row.date, 'yyyy-MM-dd', $null)
        if ($date -lt $startDate -or $date -gt $cutoffDate -or -not (Test-TargetMatch $row)) {
            continue
        }
        [pscustomobject]@{
            source_row = $index + 2
            date = $row.date
            home_team = Convert-TeamName $row.home_team
            away_team = Convert-TeamName $row.away_team
            winner = Convert-TeamName $row.winner
            first_shooter = Convert-TeamName $row.first_shooter
            extra_time_checked = $false
        }
    }
)
$shootoutPath = Join-Path $ProcessedDir 'selected_team_shootouts.csv'
$selectedShootouts | Export-Csv -LiteralPath $shootoutPath -NoTypeInformation -Encoding utf8

$duplicates = @($eligible | Group-Object date, home_team, away_team | Where-Object Count -gt 1)
$worldCupLeakage = @($eligible | Where-Object {
    $_.tournament -eq 'FIFA World Cup' -and [datetime]$_.date -ge [datetime]'2026-06-11'
})
$invalidScores = @($eligible | Where-Object { $_.home_score -lt 0 -or $_.away_score -lt 0 })
$perTeam = @(
    $teamRecords |
        Group-Object team |
        Sort-Object Name |
        ForEach-Object {
            [ordered]@{
                team = $_.Name
                records = $_.Count
                first_date = ($_.Group.date | Sort-Object | Select-Object -First 1)
                last_date = ($_.Group.date | Sort-Object | Select-Object -Last 1)
            }
        }
)

$summary = [ordered]@{
    generated_at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    source_url = "$sourceBaseUrl/results.csv"
    source_commit = $sourceCommit
    source_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $rawResultsPath).Hash.ToLowerInvariant()
    source_files = @(
        [ordered]@{ file = 'results.csv'; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $rawResultsPath).Hash.ToLowerInvariant() }
        [ordered]@{ file = 'shootouts.csv'; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $rawShootoutsPath).Hash.ToLowerInvariant() }
        [ordered]@{ file = 'goalscorers.csv'; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $rawGoalscorersPath).Hash.ToLowerInvariant() }
        [ordered]@{ file = 'former_names.csv'; sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $RawDir 'former_names.csv')).Hash.ToLowerInvariant() }
    )
    start_date_inclusive = $startDate.ToString('yyyy-MM-dd')
    cutoff_date_inclusive = $cutoffDate.ToString('yyyy-MM-dd')
    raw_match_rows = $rows.Count
    selected_match_rows = $eligible.Count
    selected_team_records = $teamRecords.Count
    selected_shootout_rows = $selectedShootouts.Count
    duplicate_match_keys = $duplicates.Count
    invalid_score_rows = $invalidScores.Count
    world_cup_2026_leakage_rows = $worldCupLeakage.Count
    name_mapping = [ordered]@{ 'DR Congo' = 'Congo DR' }
    teams = $perTeam
}
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $ProcessedDir 'data_manifest.json') -Encoding utf8

if ($eligible.Count -eq 0) { throw 'No eligible matches were produced.' }
if ($duplicates.Count -ne 0) { throw "Found $($duplicates.Count) duplicate match keys." }
if ($invalidScores.Count -ne 0) { throw "Found $($invalidScores.Count) invalid score rows." }
if ($worldCupLeakage.Count -ne 0) { throw "Found $($worldCupLeakage.Count) 2026 World Cup leakage rows." }
if (@($perTeam).Count -ne 8) { throw "Expected 8 teams but found $(@($perTeam).Count)." }

$summary | ConvertTo-Json -Depth 5
