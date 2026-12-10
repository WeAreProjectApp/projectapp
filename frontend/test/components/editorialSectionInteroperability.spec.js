import { flushPromises, mount } from '@vue/test-utils';
import { EditorContent } from '@tiptap/vue-3';
import { resolveEditorialContent } from '~/utils/editorialMetadata';

jest.mock('~/composables/useSectionAnimations', () => ({ useSectionAnimations: jest.fn() }));
jest.mock('~/composables/useAnimatedNumber', () => ({
  useAnimatedNumber: () => ({ animated: require('vue').ref(0) }),
}));

jest.mock('~/components/BusinessProposal/admin/EmojiIconField.vue', () => ({
  __esModule: true,
  default: {
    name: 'EmojiIconField',
    props: ['modelValue', 'label', 'placeholder'],
    template: `
      <label>
        <span>{{ label }}</span>
        <input
          :value="modelValue"
          :placeholder="placeholder"
          @input="$emit('update:modelValue', $event.target.value)"
        />
      </label>
    `,
  },
}));

import BaseRichTextEditor from '../../components/base/BaseRichTextEditor.vue';
import BaseRichTextContent from '../../components/base/BaseRichTextContent.vue';
import BaseSegmented from '../../components/base/BaseSegmented.vue';
import SectionEditor from '../../components/BusinessProposal/admin/SectionEditor.vue';
import TechnicalDocumentEditor from '../../components/BusinessProposal/admin/TechnicalDocumentEditor.vue';
import ConversionStrategy from '../../components/BusinessProposal/ConversionStrategy.vue';
import Investment from '../../components/BusinessProposal/Investment.vue';

const wrappers = [];

function sourceTab(wrapper) {
  return wrapper.findAll('[role="tab"]').find((tab) => tab.text() === 'richText.source');
}

async function editSource(wrapper, value) {
  await sourceTab(wrapper).trigger('click');
  await wrapper.get('[data-testid="rich-text-source-input"]').setValue(value);
}

function saveButton(wrapper, label) {
  return wrapper.findAll('button').find((button) => button.text().includes(label));
}

function render(component, props) {
  const wrapper = mount(component, {
    props,
    global: {
      components: { BaseRichTextEditor, BaseRichTextContent, BaseSegmented },
      stubs: {
        Teleport: true,
        Transition: true,
        NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
      },
    },
  });
  wrappers.push(wrapper);
  return wrapper;
}

beforeEach(() => {
  global.useI18n = () => ({ t: (key) => key });
});

afterEach(() => {
  wrappers.splice(0).forEach((wrapper) => wrapper.unmount());
  delete global.useI18n;
});

describe('section editorial interoperability', () => {
  it('moves a greeting root format into local metadata after source editing', async () => {
    const wrapper = render(SectionEditor, {
      section: {
        id: 41,
        title: 'Greeting',
        section_type: 'greeting',
        is_wide_panel: false,
        content_json: { clientName: 'Ana', inspirationalQuote: 'Mensaje original' },
        text_formats: { '/content_json/inspirationalQuote': 'markdown' },
      },
    });
    await editSource(wrapper, '**nuevo**');
    await saveButton(wrapper, 'Guardar Sección').trigger('click');

    const payload = wrapper.emitted('save')[0][0].payload;
    expect(payload.text_formats).toEqual({});
    expect(payload.content_json.inspirationalQuote).toBe('**nuevo**');
    expect(payload.content_json.text_formats).toEqual({
      '/inspirationalQuote': 'markdown_html_v1',
    });
  });

  it('moves a technical purpose root format into local metadata after source editing', async () => {
    const wrapper = render(TechnicalDocumentEditor, {
      section: {
        id: 42,
        title: 'Technical',
        is_wide_panel: false,
        content_json: { purpose: 'Propósito original', stack: [], epics: [] },
        text_formats: { '/content_json/purpose': 'markdown' },
      },
      moduleLinkOptions: [],
      itemLinkOptions: [],
      expandAll: false,
    });
    await editSource(wrapper, '**nuevo**');
    await saveButton(wrapper, 'Guardar detalle técnico').trigger('click');

    const payload = wrapper.emitted('save')[0][0].payload;
    expect(payload.text_formats).toEqual({});
    expect(payload.content_json.purpose).toBe('**nuevo**');
    expect(payload.content_json.text_formats).toEqual({
      '/purpose': 'markdown_html_v1',
    });
  });
});

describe.each([
  { type: 'conversion_strategy', field: 'intro', locator: 'conversion-strategy-intro' },
  { type: 'investment', field: 'introText', locator: 'investment-intro' },
])('proposal introduction $type', ({ type, field, locator }) => {
  const phrase = 'máquina de ventas';
  const suffix = ' y continúa en texto plano.';
  const getIntro = (wrapper) => wrapper.get('[data-testid="' + locator + '"]');

  function makeSection(source, format) {
    return {
      id: 56,
      title: 'Introducción',
      section_type: type,
      content_json: { title: 'Introducción', [field]: source },
      ...(format ? { text_formats: { ['/content_json/' + field]: format } } : {}),
    };
  }

  async function assertPreviewAndReopen(wrapper) {
    await saveButton(wrapper, 'Previsualizar').trigger('click');
    const preview = getIntro(wrapper);
    expect(preview.get('b, strong').text()).toBe(phrase);
    expect(preview.text()).toContain(suffix.trim());
    expect(preview.text()).not.toContain('<b>');

    await saveButton(wrapper, 'Guardar Sección').trigger('click');
    const payload = wrapper.emitted('save')[0][0].payload;
    expect(payload.content_json.text_formats).toEqual({ ['/' + field]: 'markdown_html_v1' });
    const section = { ...makeSection(''), ...payload };
    const reopened = render(SectionEditor, { section });
    await flushPromises();
    expect(reopened.get('.tiptap').get('b, strong').text()).toBe(phrase);

    const persistedContent = resolveEditorialContent(section.content_json, section.text_formats, '/content_json');
    const reader = type === 'investment'
      ? render(Investment, persistedContent)
      : render(ConversionStrategy, { content: persistedContent });
    expect(getIntro(reader).get('b, strong').text()).toBe(phrase);
    expect(getIntro(reader).text()).toContain(suffix.trim());
  }

  it('preserves historical inline bold through preview, save and reopen', async () => {
    const wrapper = render(SectionEditor, {
      section: makeSection('Una <b>' + phrase + '</b>' + suffix),
    });
    await flushPromises();
    expect(wrapper.get('.tiptap').get('b, strong').text()).toBe(phrase);
    await assertPreviewAndReopen(wrapper);
  });

  it('preserves the visual editor bold mark through preview, save and reopen', async () => {
    const wrapper = render(SectionEditor, { section: makeSection(phrase + suffix) });
    await flushPromises();
    const editor = wrapper.getComponent(EditorContent).props('editor');
    editor.commands.setTextSelection({ from: 1, to: phrase.length + 1 });
    editor.commands.toggleBold();
    await wrapper.vm.$nextTick();
    expect(wrapper.get('.tiptap').get('strong').text()).toBe(phrase);
    await assertPreviewAndReopen(wrapper);
  });

  it('restores persisted escaped bold while keeping code examples literal', () => {
    const stored = makeSection(
      'Una &lt;b&gt;' + phrase + '&lt;/b&gt;.\n\n' +
        '`<b>código</b>`',
      'markdown_html_v1',
    );
    const content = resolveEditorialContent(stored.content_json, stored.text_formats, '/content_json');
    const reader = type === 'investment'
      ? render(Investment, content)
      : render(ConversionStrategy, { content });
    const intro = getIntro(reader);
    expect(intro.get('b, strong').text()).toBe(phrase);
    expect(intro.get('code').text()).toBe('<b>código</b>');
    expect(intro.findAll('p')).toHaveLength(2);
  });
});
