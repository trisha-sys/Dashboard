/**
 * Oizom Ops Dashboard - live data feed.
 *
 * Paste into the Google Sheet that holds the 4 tracker tabs:
 *   Extensions -> Apps Script -> replace Code.gs with this file -> Save.
 * Then Deploy -> New deployment -> type "Web app"
 *   Execute as: Me      Who has access: Anyone
 * Copy the Web app URL and put it in Streamlit secrets as
 *   data_url = "<WEB APP URL>?key=<TOKEN>"
 *
 * The dashboard calls this URL every 5 minutes and gets the whole workbook (as .xlsx, base64 encoded).
 * Without the right key the script returns "unauthorized" and no data.
 */

// Long random secret. Must match the ?key=... at the end of data_url in Streamlit secrets.
const TOKEN = 'PASTE-YOUR-SECRET-KEY-HERE';

function doGet(e) {
  const key = (e && e.parameter && e.parameter.key) || '';
  if (!TOKEN || TOKEN.indexOf('PASTE-') === 0 || key !== TOKEN) {
    return ContentService.createTextOutput('unauthorized');
  }
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const url = 'https://docs.google.com/spreadsheets/d/' + ss.getId() + '/export?format=xlsx';
  const resp = UrlFetchApp.fetch(url, {
    headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() },
    muteHttpExceptions: true,
  });
  if (resp.getResponseCode() !== 200) {
    return ContentService.createTextOutput('error ' + resp.getResponseCode());
  }
  return ContentService
    .createTextOutput(Utilities.base64Encode(resp.getBlob().getBytes()))
    .setMimeType(ContentService.MimeType.TEXT);
}

/** Run this once from the editor (select testExport -> Run) to grant permissions and check it works. */
function testExport() {
  const out = doGet({ parameter: { key: TOKEN } }).getContent();
  Logger.log(out.indexOf('unauthorized') === 0 ? 'Set TOKEN first' : 'OK - workbook size (base64 chars): ' + out.length);
  // Touch Drive so the export permission is requested: DriveApp.getRootFolder();
}

// The line below is never called; it makes Apps Script ask for Drive read access, which the export needs.
function _scopes_() { DriveApp.getRootFolder(); }
