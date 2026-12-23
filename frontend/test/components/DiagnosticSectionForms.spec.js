/**
 * DiagnosticSectionEditor with its real section forms.
 *
 * Covers: an edit is reported once, the answer to a save leaves the form as it
 * is on screen, and a new revision takes the stored section.
 */
import { flushPromises, mount } from '@vue/test-utils';
import BaseRichTextEditor from '../../components/base/BaseRichTextEditor.vue';
import BaseRichTextListEditor from '../../components/base/BaseRichTextListEditor.vue';
import BaseSegmented from '../../components/base/BaseSegmented.vue';
import DiagnosticSectionEditor from '../../components/WebAppDiagnostic/admin/DiagnosticSectionEditor.vue';

const originalUseI18n = global.useI18n;
beforeEach(() => { global.useI18n = () => ({ t: (key) => key }); });
afterAll(() => { global.useI18n = originalUseI18n; });

const CONTENT_BY_TYPE = {
  purpose: { title: 'Propósito', severityLevels: [{ level: 'Alto', meaning: 'Impacto alto' }] },
  radiography: { title: 'Radiografía', includes: [{ title: 'Vistas' }], classificationRows: [{ dimension: 'Tamaño' }] },
  categories: { title: 'Categorías', categories: [{ key: 'security', title: 'Seguridad', findings: [{ title: 'Accesos' }] }] },
  delivery_structure: { title: 'Entrega', blocks: [{ title: 'Informe' }] },
  executive_summary: { title: 'Resumen', severityCounts: { critico: 1 } },
  cost: { title: 'Costo', paymentDescription: [{ label: 'al inicio' }] },
  timeline: { title: 'Cronograma', distribution: [{ dayRange: 'Día 1' }] },
  scope: { title: 'Alcance', considerations: ['Una'] },
};

function storedSection(type, content = CONTENT_BY_TYPE[type]) {
  return {
    id: 1, section_type: type, title: 'Sección', visibility: 'both', is_enabled: true, order: 1, content_json: content,
  };
}

function mountEditor(section) {
  return mount(DiagnosticSectionEditor, {
    props: { section },
    global: { components: { BaseRichTextEditor, BaseRichTextListEditor, BaseSegmented } },
  });
}

/** Every form starts with its index and its title, after the title of the section. */
const formTitle = (wrapper) => wrapper.findAll('input[type="text"]')[2];
const severityLevels = (wrapper) => wrapper.findAll('input[placeholder="Crítico / Alto / Medio / Bajo"]');

/** What the store does when a save comes back: a new row with the saved content. */
function answerSave(wrapper, section, content) {
  return wrapper.setProps({ section: { ...section, content_json: content } });
}

describe('DiagnosticSectionEditor with its section forms', () => {
  // Falla si el formulario y el editor se contestan sin fin, que en el sitio publicado cuelga la pestaña.
  it.each(Object.keys(CONTENT_BY_TYPE))('reports an edit of the %s form once', async (type) => {
    const wrapper = mountEditor(storedSection(type));

    await formTitle(wrapper).setValue('Título nuevo');
    await flushPromises();

    expect(wrapper.emitted('update:content')).toHaveLength(1);
    expect(wrapper.emitted('update:content')[0][0].title).toBe('Título nuevo');
  });

  // Falla si lo que se cambia adentro de un renglón no se guarda.
  it('reports an edit inside a row', async () => {
    const wrapper = mountEditor(storedSection('purpose'));

    await severityLevels(wrapper)[0].setValue('Crítico');
    await flushPromises();

    expect(wrapper.emitted('update:content')).toHaveLength(1);
    expect(wrapper.emitted('update:content')[0][0].severityLevels[0].level).toBe('Crítico');
  });

  // Falla si, al volver un guardado, desaparece lo que se escribió mientras viajaba.
  it('keeps what was typed while the previous edit was being saved', async () => {
    const section = storedSection('purpose');
    const wrapper = mountEditor(section);
    await formTitle(wrapper).setValue('Por qué');
    const [sent] = wrapper.emitted('update:content')[0];
    await formTitle(wrapper).setValue('Por qué lo hacemos');

    await answerSave(wrapper, section, sent);

    expect(formTitle(wrapper).element.value).toBe('Por qué lo hacemos');
  });

  // Falla si un renglón recién agregado desaparece antes de escribirlo, porque los vacíos no se guardan.
  it('keeps a row that is still empty when a save comes back', async () => {
    const section = storedSection('purpose');
    const wrapper = mountEditor(section);
    await wrapper.findAll('button').find((button) => button.text() === 'Agregar').trigger('click');
    await flushPromises();
    const [sent] = wrapper.emitted('update:content').at(-1);

    await answerSave(wrapper, section, sent);

    expect(sent.severityLevels).toHaveLength(1);
    expect(severityLevels(wrapper)).toHaveLength(2);
  });

  // Falla si restaurar una sección deja en pantalla lo anterior, o lo vuelve a guardar.
  it('takes the stored section when the page asks for it', async () => {
    const wrapper = mountEditor(storedSection('purpose'));
    await formTitle(wrapper).setValue('Editado');

    await wrapper.setProps({ section: storedSection('purpose', { title: 'Por defecto' }), revision: 1 });
    await flushPromises();

    expect(formTitle(wrapper).element.value).toBe('Por defecto');
    expect(severityLevels(wrapper)).toHaveLength(0);
    expect(wrapper.emitted('update:content')).toHaveLength(1);
  });

  // Falla si el texto restaurado conserva el formato del anterior, y el próximo cambio lo guarda así.
  it('forgets the format of a field when the stored section comes without it', async () => {
    const formatted = {
      ...storedSection('purpose', { title: 'Propósito', scopeNote: '**Nota**' }),
      text_formats: { '/content_json/scopeNote': 'markdown_html_v1' },
    };
    const wrapper = mountEditor(formatted);
    await formTitle(wrapper).setValue('Editado');
    await flushPromises();
    expect(wrapper.emitted('update:content')[0][0].text_formats).toEqual({ '/scopeNote': 'markdown_html_v1' });

    await wrapper.setProps({ section: storedSection('purpose', { title: 'Por defecto', scopeNote: 'Nota' }), revision: 1 });
    await formTitle(wrapper).setValue('Por defecto, editado');
    await flushPromises();

    const saved = wrapper.emitted('update:content').at(-1)[0];
    expect(saved.title).toBe('Por defecto, editado');
    expect(saved.text_formats).toBeUndefined();
  });
});
