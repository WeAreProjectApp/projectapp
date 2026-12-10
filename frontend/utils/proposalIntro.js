import { linkify } from '~/composables/useLinkify';
import { htmlToSource, sourceToHtml } from '~/utils/editorialFormat';

const BOLD_MARKER = /(?:<|&lt;)(?:b|strong)(?:\\?>|&gt;)/i;
const BOLD_PAIR = /(?:<|&lt;)(b|strong)(?:>|&gt;)([^<>]+?)(?:<|&lt;)\/\1(?:>|&gt;)/gi;

function restoreLiteralBold(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const replacements = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement?.closest('code, pre')) continue;
    const matches = [...node.data.matchAll(BOLD_PAIR)];
    if (matches.length) replacements.push({ node, matches });
  }

  for (const { node, matches } of replacements) {
    const fragment = document.createDocumentFragment();
    let offset = 0;
    for (const match of matches) {
      fragment.append(node.data.slice(offset, match.index));
      const strong = document.createElement('strong');
      strong.textContent = match[2];
      fragment.append(strong);
      offset = match.index + match[0].length;
    }
    fragment.append(node.data.slice(offset));
    node.replaceWith(fragment);
  }
  return replacements.length > 0;
}

/** The two proposal introductions accept the historical inline bold syntax. */
export function normalizeProposalIntro(source, format = 'plain') {
  if (typeof source !== 'string' || !BOLD_MARKER.test(source) || typeof document === 'undefined') {
    return { source, format };
  }

  try {
    const template = document.createElement('template');
    const plain = format === 'plain';
    template.innerHTML = plain
      ? sourceToHtml('<p>' + linkify(source).replace(/\r?\n/g, '<br>') + '</p>', 'document', { strict: false, inputHtml: true })
      : sourceToHtml(source, 'document', { strict: false });
    const hasHistoricalBold = plain && Boolean(template.content.querySelector('b, strong'));
    const restored = restoreLiteralBold(template.content);
    if (hasHistoricalBold || restored) {
      return { source: htmlToSource(template.innerHTML), format: 'markdown_html_v1' };
    }
  } catch {
    // Retain the original source if it cannot be represented by the editorial editor.
  }
  return { source, format };
}

export function renderProposalIntro(source, format) {
  if (typeof source !== 'string' || !source) return '';
  const normalized = normalizeProposalIntro(source, format);
  const html = linkify(normalized.source, normalized.format);
  return normalized.format === 'plain' ? html.replace(/\r?\n/g, '<br>') : html;
}
