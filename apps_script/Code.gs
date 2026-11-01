/* 「社内のアプリのアドレス一覧」の H列（版）・I列（版を入れた日時）を書き換える受け口。
   送ってくるのはサーバーの sheet_sync.py だけ。合言葉（SYNC_TOKEN）はスクリプトのプロパティに入れる。 */
var SHEET_NAME = 'アプリのアドレス';
var FIRST_ROW = 5;
var VER_COL = 8;  // H
var AT_COL = 9;   // I
var KEY_COL = 10; // J（自動の入れ替え係でのアプリの名前）

function doPost(e) {
  var out = function (o) {
    return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
  };
  try {
    var body = JSON.parse(e.postData.contents);
    var token = PropertiesService.getScriptProperties().getProperty('SYNC_TOKEN');
    if (!token || body.token !== token) return out({ ok: false, error: 'unauthorized' });
    var lock = LockService.getScriptLock();
    lock.waitLock(20000);
    try {
      var sheet = SpreadsheetApp.getActive().getSheetByName(SHEET_NAME);
      var last = sheet.getLastRow();
      var keys = last >= FIRST_ROW ? sheet.getRange(FIRST_ROW, KEY_COL, last - FIRST_ROW + 1, 1).getValues() : [];
      var rowOf = {};
      for (var i = 0; i < keys.length; i++) {
        var k = String(keys[i][0]).trim();
        if (k) rowOf[k] = FIRST_ROW + i;
      }
      var updated = [];
      var missing = [];
      (body.updates || []).forEach(function (u) {
        var row = rowOf[u.key];
        if (!row) { missing.push(u.key); return; }
        sheet.getRange(row, VER_COL, 1, 2).setValues([[String(u.version), String(u.at)]]);
        updated.push(u.key);
      });
      if (body.latest) {
        var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(body.latest));
        if (m) sheet.getRange('A3').setValue('最終更新日：' + m[1] + '年' + Number(m[2]) + '月' + Number(m[3]) + '日');
      }
      return out({ ok: true, updated: updated, missing: missing });
    } finally {
      lock.releaseLock();
    }
  } catch (err) {
    return out({ ok: false, error: String(err) });
  }
}
