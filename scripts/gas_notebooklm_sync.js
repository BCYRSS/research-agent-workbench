/**
 * Google Apps Script: Sync Cloud Journal Digest -> Bilingual Google Doc (for NotebookLM) + Optional Gmail Digest
 * Setup:
 * 1. Create a Google Doc inside a Google Drive subfolder (e.g. ResearchHub/) so top-level tidy rules won't move it.
 * 2. Open https://script.google.com -> New Project -> paste this script.
 * 3. Fill in DIGEST_URL (https://your-domain-or-ip/hub-YOUR_TOKEN/digest_latest.json) and DOC_ID below.
 * 4. Run syncJournalDigestToDoc() once to authorize Docs/Translate, then add a Daily Trigger (07:00-08:00).
 */

const CONFIG = {
  DIGEST_URL: 'http://YOUR_SERVER_IP_OR_DOMAIN/hub-REPLACE_WITH_YOUR_TOKEN/digest_latest.json',
  DOC_ID: 'REPLACE_WITH_YOUR_GOOGLE_DOC_ID',
  BILINGUAL_TRANSLATE: true, // Uses built-in free LanguageApp (en -> zh-CN)
  SEND_GMAIL_DIGEST: false,  // Keep false to push silently into Google Docs for NotebookLM only
  EMAIL_TO: '',              // Optional override if SEND_GMAIL_DIGEST is true
  MAX_SEEN_CACHE: 600,
};

function translateEnToZh_(text) {
  if (!CONFIG.BILINGUAL_TRANSLATE || !text) return '';
  const clean = String(text).trim();
  if (!clean) return '';
  try {
    const snippet = clean.length > 4500 ? clean.slice(0, 4500) + '...' : clean;
    return LanguageApp.translate(snippet, 'en', 'zh-CN') || '';
  } catch (err) {
    Logger.log('Translate skipped: ' + err);
    return '';
  }
}

function syncJournalDigestToDoc() {
  if (CONFIG.DIGEST_URL.includes('REPLACE_') || CONFIG.DIGEST_URL.includes('YOUR_SERVER') || CONFIG.DOC_ID.includes('REPLACE_')) {
    throw new Error('Please set real DIGEST_URL and DOC_ID first.');
  }

  const resp = UrlFetchApp.fetch(CONFIG.DIGEST_URL, { muteHttpExceptions: true });
  if (resp.getResponseCode() !== 200) {
    throw new Error('Failed to fetch cloud digest: HTTP ' + resp.getResponseCode());
  }
  const payload = JSON.parse(resp.getContentText('UTF-8'));

  const props = PropertiesService.getScriptProperties();
  const seenList = JSON.parse(props.getProperty('SEEN_UIDS') || '[]');
  const seenSet = new Set(seenList);

  const newArticles = (payload.articles || []).filter(a => a.uid && !seenSet.has(a.uid));
  const newNews = (payload.news || []).filter(n => n.uid && !seenSet.has(n.uid));

  if (newArticles.length === 0 && newNews.length === 0) {
    Logger.log('No new high-relevance articles or news today.');
    return;
  }

  const doc = DocumentApp.openById(CONFIG.DOC_ID);
  const body = doc.getBody();
  const dateStr = Utilities.formatDate(new Date(), 'Asia/Shanghai', 'yyyy-MM-dd HH:mm');
  const mailBlocks = [];

  body.appendParagraph('====================================');
  body.appendParagraph('Top Journal & Frontier Update (' + dateStr + ')')
    .setHeading(DocumentApp.ParagraphHeading.HEADING1);

  if (newArticles.length > 0) {
    body.appendParagraph('I. Relevant Papers (' + newArticles.length + ')')
      .setHeading(DocumentApp.ParagraphHeading.HEADING2);
    mailBlocks.push('=== I. Relevant Papers (' + newArticles.length + ') ===');

    newArticles.forEach((a, idx) => {
      const titleZh = translateEnToZh_(a.title);
      const absZh = translateEnToZh_(a.abstract);
      const tagStr = (a.matched_tags || []).join(', ');
      const header = (idx + 1) + '. [' + a.journal_short + '] ' + (titleZh ? titleZh + ' / ' : '') + a.title;

      body.appendParagraph(header).setHeading(DocumentApp.ParagraphHeading.HEADING3);
      body.appendParagraph(
        'Date: ' + a.published_at +
        ' | Score: ' + a.score +
        (tagStr ? ' | Tags: ' + tagStr : '') +
        (a.is_oa ? ' | Open Access' : '')
      );
      if (a.authors) body.appendParagraph('Authors: ' + a.authors);
      if (a.doi) body.appendParagraph('DOI: ' + a.doi + ' | https://doi.org/' + a.doi);
      if (absZh) body.appendParagraph('[ZH Abstract] ' + absZh);
      if (a.abstract) body.appendParagraph('[Abstract] ' + a.abstract);
      seenList.push(a.uid);

      if (idx < 15) {
        mailBlocks.push(
          header +
          (absZh ? '\nAbstract: ' + absZh : '') +
          '\nLink: ' + (a.doi ? 'https://doi.org/' + a.doi : (a.url || ''))
        );
      }
    });
  }

  if (newNews.length > 0) {
    body.appendParagraph('II. Field News (' + newNews.length + ')')
      .setHeading(DocumentApp.ParagraphHeading.HEADING2);
    mailBlocks.push('\n=== II. Field News (' + newNews.length + ') ===');

    newNews.forEach((n, idx) => {
      const titleZh = translateEnToZh_(n.title);
      const sumZh = translateEnToZh_(n.summary);
      const header = (idx + 1) + '. [' + n.source_name + '] ' + (titleZh ? titleZh + ' / ' : '') + n.title;

      body.appendParagraph(header).setHeading(DocumentApp.ParagraphHeading.HEADING3);
      body.appendParagraph('Date: ' + n.published_at + ' | Link: ' + n.link);
      if (sumZh) body.appendParagraph('[ZH Summary] ' + sumZh);
      if (n.summary) body.appendParagraph('[Summary] ' + n.summary);
      seenList.push(n.uid);

      if (idx < 10) {
        mailBlocks.push(header + (sumZh ? '\nSummary: ' + sumZh : '') + '\nLink: ' + n.link);
      }
    });
  }

  doc.saveAndClose();
  props.setProperty('SEEN_UIDS', JSON.stringify(seenList.slice(-CONFIG.MAX_SEEN_CACHE)));

  if (CONFIG.SEND_GMAIL_DIGEST) {
    const to = CONFIG.EMAIL_TO || Session.getActiveUser().getEmail();
    const subj = '[Journal Radar] ' + dateStr.slice(0, 10) + ': ' + newArticles.length + ' papers + ' + newNews.length + ' news';
    MailApp.sendEmail(to, subj, mailBlocks.join('\n\n'));
  }

  Logger.log('Synced ' + newArticles.length + ' papers and ' + newNews.length + ' news items.');
}
