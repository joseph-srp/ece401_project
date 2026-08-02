param(
    [string]$ProcessedDir = (Join-Path $PSScriptRoot '..\data\processed')
)

$ErrorActionPreference = 'Stop'
$matchPath = Join-Path $ProcessedDir 'selected_team_matches.csv'
$matches = @(Import-Csv -LiteralPath $matchPath)

# Candidate matches were identified from shootouts.csv, official knockout-stage
# records, and goals in goalscorers.csv with a minute greater than 90.
$reviewSpecs = @(
    @{ date='2022-12-05'; home='Japan'; away='Croatia'; et=$true;  pso=$true;  h90=1; a90=1; url='https://www.fifa.com/en/articles/tomiyasu-japan-croatia-post-match-fifa-world-cup-qatar-2022-arsenal'; note='FIFA records a 1-1 draw followed by a shootout; the match proceeded through extra time.' },
    @{ date='2022-12-09'; home='Netherlands'; away='Argentina'; et=$true;  pso=$true;  h90=2; a90=2; url='https://www.fifa.com/en/articles/netherlands-argentina-nahuel-molina-lionel-messi-lionel-scaloni-louis-van-gaal-fifa-world-cup-qatar-2022'; note='The 90+10 equaliser made it 2-2 and forced extra time.' },
    @{ date='2023-06-14'; home='Netherlands'; away='Croatia'; et=$true;  pso=$false; h90=2; a90=2; url='https://www.uefa.com/uefanationsleague/news/0282-1841c89faf2f-f449471df8eb-1000--netherlands-2-4-croatia-aet-modric-stars-as-vatreni-win-c/'; note='UEFA records 2-2 at the end of regulation and two Croatia goals in extra time.' },
    @{ date='2024-01-28'; home='Egypt'; away='Congo DR'; et=$true;  pso=$true;  h90=1; a90=1; url='https://www.cafonline.com/media/uy2hkb0c/m40-egy-v-cgo-post-match-report-v2.pdf'; note='CAF post-match report records 1-1 through extra time before penalties.' },
    @{ date='2024-02-03'; home='Qatar'; away='Uzbekistan'; et=$true;  pso=$true;  h90=1; a90=1; url='https://assets.the-afc.com/2023_AFC_Asian_Cup/Downloads/Publication/AFC-Asian-Cup-Qatar-2023%E2%84%A2-Reliving-Asia%27s-Finest-Hour.pdf'; note='AFC records 1-1 AET and a 3-2 penalty shootout.' },
    @{ date='2024-02-10'; home='South Africa'; away='Congo DR'; et=$true;  pso=$true;  h90=0; a90=0; url='https://www.cafonline.com/caf-africa-cup-of-nations/news/south-africa-secure-totalenergies-caf-afcon-bronze-after-shootout/'; note='CAF states that the match was goalless after 120 minutes.' },
    @{ date='2024-03-23'; home='Tunisia'; away='Croatia'; et=$false; pso=$true;  h90=0; a90=0; url='https://inside.fifa.com/advancing-football/news/croatia-beats-tunisia-on-penalties'; note='FIFA describes a 0-0 match followed by a shootout, without extra time.' },
    @{ date='2024-03-26'; home='New Zealand'; away='Tunisia'; et=$false; pso=$true;  h90=0; a90=0; url='https://inside.fifa.com/advancing-football/news/flurry-of-goals-concludes-inaugural-fifa-series'; note='FIFA states that regulation time ended 0-0 before spot-kicks.' },
    @{ date='2024-07-01'; home='Portugal'; away='Slovenia'; et=$true;  pso=$true;  h90=0; a90=0; url='https://www.uefa.com/uefaeuro/history/news/028f-1b444b669763-02cf9eef0516-1000--portugal-0-0-slovenia-aet-3-0-pens-diogo-costa-heroics-take-/'; note='UEFA records 0-0 after regulation and extra time.' },
    @{ date='2024-07-05'; home='Portugal'; away='France'; et=$true;  pso=$true;  h90=0; a90=0; url='https://www.uefa.com/uefaeuro/history/news/028f-1b4c52293b81-d35abf4d3953-1000--portugal-0-0-france-aet-3-5-pens-les-bleus-edge-through-on-/'; note='UEFA records a goalless 120 minutes before penalties.' },
    @{ date='2024-07-14'; home='Argentina'; away='Colombia'; et=$true;  pso=$false; h90=0; a90=0; url='https://cdn.conmebol.com/wp-content/uploads/2024/12/LIBRO-GET-CONMEBOL-INGLES-04-12-24.pdf'; note='CONMEBOL tournament study and goal data place the only goal at minute 112.' },
    @{ date='2025-03-23'; home='Portugal'; away='Denmark'; et=$true;  pso=$false; h90=3; a90=2; url='https://www.uefa.com/uefanationsleague/news/0297-1d597bc326c5-9a0931e9abb7-1000--portugal-5-2-denmark-aet-agg-5-3-francisco-trincao-double-h/'; note='Trincao equalised the tie at 86 minutes; goals at 91 and 115 made the final score 5-2.' },
    @{ date='2025-03-23'; home='Spain'; away='Netherlands'; et=$true;  pso=$true;  h90=2; a90=2; url='https://www.uefa.com/uefanationsleague/news/0297-1d597367b2ea-b01b9ce22e51-1000--spain-3-3-netherlands-agg-5-5-spain-win-5-4-on-pens-champ/'; note='The match was 2-2 after 90 minutes; both sides scored once in extra time.' },
    @{ date='2025-06-08'; home='Portugal'; away='Spain'; et=$true;  pso=$true;  h90=2; a90=2; url='https://www.uefa.com/uefanationsleague/news/029a-1df446a2d81d-0bc47d9324a5-1000--portugal-vs-spain-report-selecao-create-nations-league-histo/'; note='All four goals were scored by minute 61; extra time remained 2-2.' },
    @{ date='2025-11-16'; home='Nigeria'; away='Congo DR'; et=$true;  pso=$true;  h90=1; a90=1; url='https://www.cafonline.com/fifa-world-cup/news/dr-congo-edge-nigeria-on-penalties-to-reach-inter-confederation-play-off/'; note='CAF records a 1-1 draw after extra time before penalties.' },
    @{ date='2025-11-18'; home='Iran'; away='Uzbekistan'; et=$false; pso=$true;  h90=0; a90=0; url='https://alainclub.ae/en/news/uzbekistan-crowned-champions-of-the-al-ain-international-cup/'; note='The tournament host states that the shootout followed a goalless regular-time draw.' },
    @{ date='2026-01-03'; home='Mali'; away='Tunisia'; et=$true;  pso=$true;  h90=1; a90=1; url='https://www.cafonline.com/afcon2025/news/djigui-diarra-the-hero-as-mali-edge-tunisia-on-penalties-to-reach-the-quarter-finals/'; note='A 90+6 penalty made it 1-1 and forced extra time; no further goal was scored.' },
    @{ date='2026-01-06'; home='Algeria'; away='Congo DR'; et=$true;  pso=$false; h90=0; a90=0; url='https://www.cafonline.com/afcon2025/news/super-sub-boulbinas-extra-time-stunner-sends-algeria-to-quarter-finals-defending-champions-cote-divoire-march-into-quarter-finals/'; note='CAF records the only goal deep in extra time.' },
    @{ date='2026-03-30'; home='Uzbekistan'; away='Venezuela'; et=$false; pso=$true;  h90=0; a90=0; url='https://www.fifa.com/en/tournaments/series/articles/fifa-series-matchday-six-round-up'; note='FIFA Series records 0-0 followed by a 5-4 shootout, without an extra-time period.' },
    @{ date='2026-03-31'; home='Congo DR'; away='Jamaica'; et=$true;  pso=$false; h90=0; a90=0; url='https://www.fifa.com/en/articles/congo-dr-jamaica-match-report-quotes'; note='FIFA records the only goal at minute 100 in extra time.' }
)

$reviewRows = @()
$reviewLookup = @{}
foreach ($spec in $reviewSpecs) {
    $found = @($matches | Where-Object {
        $_.date -eq $spec.date -and $_.home_team -eq $spec.home -and $_.away_team -eq $spec.away
    })
    if ($found.Count -ne 1) {
        throw "Expected exactly one source match for $($spec.date) $($spec.home)-$($spec.away); found $($found.Count)."
    }
    $match = $found[0]
    $changed = ([int]$match.home_score -ne $spec.h90) -or ([int]$match.away_score -ne $spec.a90)
    $key = "$($spec.date)|$($spec.home)|$($spec.away)"
    $reviewLookup[$key] = $spec
    $reviewRows += [pscustomobject][ordered]@{
        source_row = [int]$match.source_row
        date = $spec.date
        home_team = $spec.home
        away_team = $spec.away
        tournament = $match.tournament
        source_home_score = [int]$match.home_score
        source_away_score = [int]$match.away_score
        went_to_extra_time = [bool]$spec.et
        penalty_shootout = [bool]$spec.pso
        score_90_home = [int]$spec.h90
        score_90_away = [int]$spec.a90
        score_changed_for_90 = [bool]$changed
        verification_status = 'verified'
        primary_source_url = $spec.url
        verification_note = $spec.note
    }
}

$reviewPath = Join-Path $ProcessedDir 'extra_time_review.csv'
$reviewRows | Sort-Object date,home_team | Export-Csv -LiteralPath $reviewPath -NoTypeInformation -Encoding utf8
$extraTimePath = Join-Path $ProcessedDir 'extra_time_matches.csv'
$reviewRows | Where-Object went_to_extra_time | Sort-Object date,home_team |
    Export-Csv -LiteralPath $extraTimePath -NoTypeInformation -Encoding utf8

$correctedMatches = @(
    foreach ($match in $matches) {
        $key = "$($match.date)|$($match.home_team)|$($match.away_team)"
        $spec = $reviewLookup[$key]
        $checked = $null -ne $spec
        $correctedHome = if ($checked) { [int]$spec.h90 } else { [int]$match.home_score }
        $correctedAway = if ($checked) { [int]$spec.a90 } else { [int]$match.away_score }
        [pscustomobject][ordered]@{
            source_row = [int]$match.source_row
            date = $match.date
            home_team = $match.home_team
            away_team = $match.away_team
            home_score = $correctedHome
            away_score = $correctedAway
            source_home_score = [int]$match.home_score
            source_away_score = [int]$match.away_score
            tournament = $match.tournament
            city = $match.city
            country = $match.country
            neutral = [bool]::Parse($match.neutral)
            target_home = [bool]::Parse($match.target_home)
            target_away = [bool]::Parse($match.target_away)
            went_to_extra_time = if ($checked) { [bool]$spec.et } else { $null }
            extra_time_checked = [bool]$checked
            score_adjusted_to_90 = ([int]$match.home_score -ne $correctedHome) -or ([int]$match.away_score -ne $correctedAway)
            score_basis = if ($checked) { 'verified_90_minutes' } else { 'source_score_assumed_90_minutes' }
            verification_source_url = if ($checked) { $spec.url } else { '' }
        }
    }
)
$correctedMatchPath = Join-Path $ProcessedDir 'selected_team_matches_90min.csv'
$correctedMatches | Export-Csv -LiteralPath $correctedMatchPath -NoTypeInformation -Encoding utf8

$correctedRecords = @(
    foreach ($match in $correctedMatches) {
        if ($match.target_home) {
            [pscustomobject][ordered]@{
                source_row = $match.source_row; date = $match.date; team = $match.home_team; opponent = $match.away_team
                gf = $match.home_score; ga = $match.away_score; source_gf = $match.source_home_score; source_ga = $match.source_away_score
                venue_role = if ($match.neutral) { 'neutral' } else { 'home' }; neutral = $match.neutral
                tournament = $match.tournament; went_to_extra_time = $match.went_to_extra_time
                extra_time_checked = $match.extra_time_checked; score_adjusted_to_90 = $match.score_adjusted_to_90
                score_basis = $match.score_basis
            }
        }
        if ($match.target_away) {
            [pscustomobject][ordered]@{
                source_row = $match.source_row; date = $match.date; team = $match.away_team; opponent = $match.home_team
                gf = $match.away_score; ga = $match.home_score; source_gf = $match.source_away_score; source_ga = $match.source_home_score
                venue_role = if ($match.neutral) { 'neutral' } else { 'away' }; neutral = $match.neutral
                tournament = $match.tournament; went_to_extra_time = $match.went_to_extra_time
                extra_time_checked = $match.extra_time_checked; score_adjusted_to_90 = $match.score_adjusted_to_90
                score_basis = $match.score_basis
            }
        }
    }
)
$correctedRecordPath = Join-Path $ProcessedDir 'selected_team_records_90min.csv'
$correctedRecords | Export-Csv -LiteralPath $correctedRecordPath -NoTypeInformation -Encoding utf8

$changedRows = @($reviewRows | Where-Object score_changed_for_90)
$manifest = [ordered]@{
    generated_at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    candidate_matches_reviewed = $reviewRows.Count
    verified_extra_time_matches = @($reviewRows | Where-Object went_to_extra_time).Count
    verified_no_extra_time_shootouts = @($reviewRows | Where-Object { -not $_.went_to_extra_time -and $_.penalty_shootout }).Count
    matches_with_score_changes = $changedRows.Count
    corrected_match_rows = $correctedMatches.Count
    corrected_team_records = $correctedRecords.Count
    corrected_match_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $correctedMatchPath).Hash.ToLowerInvariant()
    corrected_record_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $correctedRecordPath).Hash.ToLowerInvariant()
}
$manifestPath = Join-Path $ProcessedDir 'extra_time_manifest.json'
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding utf8

if ($reviewRows.Count -ne 20) { throw "Expected 20 reviewed candidates; found $($reviewRows.Count)." }
if (@($reviewRows | Where-Object went_to_extra_time).Count -ne 16) { throw 'Expected 16 verified extra-time matches.' }
if ($changedRows.Count -ne 6) { throw "Expected 6 score corrections; found $($changedRows.Count)." }
if ($correctedMatches.Count -ne $matches.Count) { throw 'Corrected match row count changed.' }
if ($correctedRecords.Count -ne 382) { throw "Expected 382 corrected team records; found $($correctedRecords.Count)." }

$manifest | ConvertTo-Json -Depth 4
