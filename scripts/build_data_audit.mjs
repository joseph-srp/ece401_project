import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const projectRoot = process.argv[2];
if (!projectRoot) throw new Error("Usage: node build_data_audit.mjs <project-root>");

const processedDir = path.join(projectRoot, "data", "processed");
const outputDir = path.join(projectRoot, "outputs", "data-acquisition");
const manifestText = await fs.readFile(path.join(processedDir, "data_manifest.json"), "utf8");
const manifest = JSON.parse(manifestText.replace(/^\uFEFF/, ""));
const extraManifestText = await fs.readFile(path.join(processedDir, "extra_time_manifest.json"), "utf8");
const extraManifest = JSON.parse(extraManifestText.replace(/^\uFEFF/, ""));
const csvText = (await fs.readFile(path.join(processedDir, "selected_team_matches.csv"), "utf8")).replace(/^\uFEFF/, "");
const reviewCsvText = (await fs.readFile(path.join(processedDir, "extra_time_review.csv"), "utf8")).replace(/^\uFEFF/, "");
const reviewWorkbook = await Workbook.fromCSV(reviewCsvText, { sheetName: "Review" });
const reviewValues = reviewWorkbook.worksheets.getItem("Review").getUsedRange().values;

const workbook = await Workbook.fromCSV(csvText, { sheetName: "Matches" });
const summary = workbook.worksheets.add("Summary");
const coverage = workbook.worksheets.add("Team Coverage");
const extraTime = workbook.worksheets.add("Extra Time Review");
const changes = workbook.worksheets.add("90min Changes");
const matches = workbook.worksheets.getItem("Matches");

summary.getRange("A1:D1").merge();
summary.getRange("A1").values = [["International Match Data Audit"]];
summary.getRange("A3:B17").values = [
  ["Metric", "Value"],
  ["Source commit", manifest.source_commit],
  ["Source SHA-256", manifest.source_sha256],
  ["Training window", `${manifest.start_date_inclusive} to ${manifest.cutoff_date_inclusive}`],
  ["Raw match rows", manifest.raw_match_rows],
  ["Selected match rows", manifest.selected_match_rows],
  ["Team-match records", manifest.selected_team_records],
  ["Relevant shootouts", manifest.selected_shootout_rows],
  ["Duplicate match keys", manifest.duplicate_match_keys],
  ["Invalid score rows", manifest.invalid_score_rows],
  ["2026 World Cup leakage", manifest.world_cup_2026_leakage_rows],
  ["Extra-time candidates reviewed", extraManifest.candidate_matches_reviewed],
  ["Verified extra-time matches", extraManifest.verified_extra_time_matches],
  ["90-minute score corrections", extraManifest.matches_with_score_changes],
  ["Corrected team-match records", extraManifest.corrected_team_records],
];
summary.getRange("A19:B20").values = [
  ["Source", "URL"],
  ["results.csv", manifest.source_url],
];

extraTime.getRangeByIndexes(0, 0, reviewValues.length, reviewValues[0].length).values = reviewValues;
const changedValues = [reviewValues[0], ...reviewValues.slice(1).filter((row) => String(row[11]).toLowerCase() === "true")];
changes.getRangeByIndexes(0, 0, changedValues.length, changedValues[0].length).values = changedValues;

coverage.getRange("A1:D1").merge();
coverage.getRange("A1").values = [["Target-Team Coverage"]];
coverage.getRange("A3:D3").values = [["Team", "Records", "First date", "Last date"]];
coverage.getRange(`A4:D${manifest.teams.length + 3}`).values = manifest.teams.map((item) => [
  item.team,
  item.records,
  item.first_date,
  item.last_date,
]);

for (const sheet of [summary, coverage, matches, extraTime, changes]) {
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows([matches, extraTime, changes].includes(sheet) ? 1 : 3);
}

for (const sheet of [summary, coverage]) {
  sheet.getRange("A1:D1").format = {
    fill: "#173F5F",
    font: { bold: true, color: "#FFFFFF", size: 16 },
    rowHeight: 28,
  };
  sheet.getRange("A3:D3").format = {
    fill: "#20639B",
    font: { bold: true, color: "#FFFFFF" },
    borders: { preset: "outside", style: "thin", color: "#173F5F" },
  };
}
summary.getRange("A4:A17").format.font = { bold: true };
summary.getRange("A3:B17").format.borders = { preset: "inside", style: "thin", color: "#D9E2F3" };
summary.getRange("A19:B20").format.borders = { preset: "inside", style: "thin", color: "#D9E2F3" };
summary.getRange("A19:B19").format = { fill: "#20639B", font: { bold: true, color: "#FFFFFF" } };
summary.getRange("A1:D20").format.autofitColumns();
summary.getRange("A:A").format.columnWidth = 24;
summary.getRange("B:B").format.columnWidth = 76;

coverage.getRange("A3:D11").format.borders = { preset: "inside", style: "thin", color: "#D9E2F3" };
coverage.getRange("A3:D11").format.autofitColumns();
coverage.getRange("A:A").format.columnWidth = 20;

matches.getRange("A1:M1").format = {
  fill: "#20639B",
  font: { bold: true, color: "#FFFFFF" },
};
matches.getRange("A1:M20").format.autofitColumns();
matches.getRange("A:A").format.columnWidth = 14;
matches.getRange("B:B").format.columnWidth = 14;
matches.getRange("C:D").format.columnWidth = 18;
matches.getRange("E:F").format.columnWidth = 14;
matches.getRange("G:G").format.columnWidth = 30;
matches.getRange("H:I").format.columnWidth = 20;
matches.getRange("J:M").format.columnWidth = 20;

for (const sheet of [extraTime, changes]) {
  sheet.getRange("A1:O1").format = {
    fill: "#20639B",
    font: { bold: true, color: "#FFFFFF" },
  };
  sheet.getRange("A1:O21").format.autofitColumns();
  sheet.getRange("A:A").format.columnWidth = 14;
  sheet.getRange("B:B").format.columnWidth = 14;
  sheet.getRange("C:D").format.columnWidth = 18;
  sheet.getRange("E:E").format.columnWidth = 30;
  sheet.getRange("N:N").format.columnWidth = 55;
  sheet.getRange("O:O").format.columnWidth = 65;
}

const errorScan = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "final formula error scan",
});
if (errorScan.ndjson.includes("#REF!") || errorScan.ndjson.includes("#DIV/0!")) {
  throw new Error(errorScan.ndjson);
}

await fs.mkdir(outputDir, { recursive: true });
for (const [sheetName, range, filename] of [
  ["Summary", "A1:D20", "summary-preview.png"],
  ["Team Coverage", "A1:D11", "coverage-preview.png"],
  ["Matches", "A1:M20", "matches-preview.png"],
  ["Extra Time Review", "A1:O21", "extra-time-preview.png"],
  ["90min Changes", "A1:O7", "90min-changes-preview.png"],
]) {
  const preview = await workbook.render({ sheetName, range, scale: 1.5, format: "png" });
  await fs.writeFile(path.join(outputDir, filename), new Uint8Array(await preview.arrayBuffer()));
}

const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(path.join(outputDir, "data_audit.xlsx"));
const keyCheck = await workbook.inspect({
  kind: "table",
  range: "90min Changes!A1:O7",
  include: "values,formulas",
  tableMaxRows: 7,
  tableMaxCols: 15,
});
console.log(keyCheck.ndjson);
console.log(JSON.stringify({ output: path.join(outputDir, "data_audit.xlsx"), sheets: 5 }));
