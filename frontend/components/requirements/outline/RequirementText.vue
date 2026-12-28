<script>
/**
 * Markdown as elements, never as HTML: whatever somebody writes as markup is read as text.
 * With `copyable`, each email, link or code gets its own button, and a line without any of
 * them can be copied whole unless it is only a note.
 */
import { computed, defineComponent, h } from 'vue'
import { kindOf, readText } from '~/utils/requirementOutline'
import { safeHref } from '~/utils/safeHref'
import RequirementCopy from './RequirementCopy.vue'

const plain = tokens => (tokens || []).map(token => (
  token.type === 'br' ? '\n' : token.tokens ? plain(token.tokens) : token.text ?? ''
)).join('')
const hasTarget = tokens => (tokens || []).some(token => (
  ['codespan', 'link'].includes(token.type) || hasTarget(token.tokens)
))
/** The box of an email already sets it apart. When it goes to the next row, a dot before it would be left alone. */
const DOT_BEFORE = /\s+[·•|–—-]\s*$/
const DOT_AFTER = /^\s*[·•|–—-]\s+/
/** A long email breaks after its «@» before breaking a word. */
const breakable = (text) => {
  const domain = text.indexOf('@') + 1
  return domain ? [text.slice(0, domain), h('wbr'), text.slice(domain)] : text
}
/** «**Title:** The garden» copies only the garden. */
function withoutName(tokens) {
  const [first, ...rest] = tokens
  const text = plain(rest)
  return first?.type === 'strong' && (/:\s*$/.test(first.text) || /^\s*:/.test(text)) ? text.replace(/^\s*:/, '') : plain(tokens)
}

export default defineComponent({
  name: 'RequirementText',
  props: {
    source: { type: String, default: '' },
    /** '' reads, 'targets' copies emails, links and codes, 'all' copies plain lines too. */
    copyable: { type: String, default: '' },
  },
  setup(props) {
    const tokens = computed(() => readText(props.source))

    /** The button never leaves its value: a long email breaks inside its own box. */
    const target = (node, text) => (props.copyable
      ? h('span', { class: 'inline-flex max-w-full items-center gap-x-1 align-middle' }, [
          h('span', { class: 'min-w-0' }, [node]),
          h('span', { class: 'shrink-0' }, [h(RequirementCopy, { text, kind: kindOf(text) })]),
        ])
      : node)

    function anchor(token) {
      const text = plain(token.tokens) || token.text
      const address = token.href.replace(/^mailto:/i, '')
      if (address === text && kindOf(text) === 'email') return target(h('span', { class: 'font-medium' }, breakable(text)), text)
      if (!safeHref(token.href)) return text
      const link = h('a', {
        href: token.href, target: '_blank', rel: 'noopener noreferrer',
        // The address to test is often a link: it is read with any colour that the account chooses.
        class: 'text-text-default underline underline-offset-2',
      }, inline(token.tokens))
      return target(link, address)
    }

    const inlineRenderers = {
      strong: token => h('strong', { class: 'font-semibold' }, inline(token.tokens)),
      em: token => h('em', inline(token.tokens)),
      del: token => h('del', inline(token.tokens)),
      br: () => h('br'),
      link: anchor,
      image: token => token.text,
      checkbox: token => h('span', { 'aria-hidden': 'true' }, token.checked ? '☑ ' : '☐ '),
      codespan(token) {
        const kind = kindOf(token.text)
        const code = h('code', { class: ['rounded border border-border-default bg-surface px-1.5 py-0.5 text-[0.95em]',
          props.copyable && 'inline-block max-w-full'] }, breakable(token.text))
        return target(kind === 'link' ? h('a', { href: token.text, target: '_blank', rel: 'noopener noreferrer' }, [code]) : code, token.text)
      },
    }
    function inline(list) {
      const boxed = token => props.copyable && ['codespan', 'link'].includes(token?.type)
      return (list || []).map((token, index) => {
        const render = inlineRenderers[token.type]
        if (render) return render(token)
        if (token.tokens) return inline(token.tokens)
        let text = token.text ?? token.raw
        if (boxed(list[index + 1])) text = text.replace(DOT_BEFORE, ' ')
        if (boxed(list[index - 1])) text = text.replace(DOT_AFTER, ' ')
        return text
      })
    }
    /** A line of its own: it offers one copy when nothing inside it has one. */
    function line(list) {
      const content = inline(list)
      const text = props.copyable === 'all' && !hasTarget(list) ? withoutName(list).trim() : ''
      // The word joiner keeps the button beside the last word instead of alone on the next row.
      return text ? [...content, h('span', { class: 'select-none', 'aria-hidden': 'true' }, '\u2060'),
        h('span', { class: 'ml-1 inline-flex align-middle' }, [h(RequirementCopy, { text })])] : content
    }

    const blockRenderers = {
      space: () => null,
      hr: () => h('hr', { class: 'border-border-default' }),
      paragraph: token => h('p', line(token.tokens)),
      text: token => line(token.tokens || [token]),
      // Headings inside a requirement are captions: they must not break the outline of the page.
      heading: token => h('p', { class: 'font-semibold' }, inline(token.tokens)),
      blockquote: token => h('blockquote', { class: 'space-y-2 border-l-4 border-border-default pl-3' }, blocks(token.tokens)),
      code: token => h('pre', { class: 'max-w-full overflow-x-auto rounded-lg bg-surface-raised p-3 text-[0.95em]' }, [h('code', token.text)]),
      list(token) {
        const items = token.items.map(item => h('li', { class: 'space-y-1 pl-1' }, blocks(item.tokens)))
        return token.ordered
          ? h('ol', { start: token.start || 1, class: 'list-decimal space-y-1 pl-5 marker:font-semibold' }, items)
          : h('ul', { class: 'list-disc space-y-1 pl-5' }, items)
      },
      table(token) {
        const cell = (tag, item) => h(tag, {
          class: 'border border-border-default px-2 py-1 text-left align-top', style: item.align ? { textAlign: item.align } : undefined,
        }, inline(item.tokens))
        // A narrow table keeps its words whole and slides inside its own box.
        return h('div', { class: 'max-w-full overflow-x-auto', tabindex: 0 }, [h('table', { class: 'w-full border-collapse [overflow-wrap:break-word]' }, [
          h('thead', [h('tr', token.header.map(item => cell('th', item)))]),
          h('tbody', token.rows.map(row => h('tr', row.map(item => cell('td', item))))),
        ])])
      },
    }
    function blocks(list) {
      return (list || []).map(token => {
        const render = blockRenderers[token.type] || (inlineRenderers[token.type] && (item => inline([item])))
        return render ? render(token) : h('p', token.raw)
      })
    }

    return () => h('div', { class: 'min-w-0 space-y-2 [overflow-wrap:anywhere]' }, blocks(tokens.value))
  },
})
</script>
