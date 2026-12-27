/**
 * Tests for BaseCurrencyInput.
 *
 * Covers: live es-CO thousands formatting, numeric emit, null on empty,
 * decimal comma support, pasted amounts, external modelValue prefill/reset.
 */
import { mount } from '@vue/test-utils';
import BaseCurrencyInput from '../../../components/base/BaseCurrencyInput.vue';

function mountInput(props = {}) {
  return mount(BaseCurrencyInput, { props });
}

async function type(wrapper, value) {
  const input = wrapper.find('input');
  await input.setValue(value);
  return input;
}

/** What a paste event carries; an image or an empty clipboard has no text. */
const clipboard = (text) => ({ clipboardData: { getData: () => text } });

/** Pastes over the whole field, empty or not. */
async function paste(wrapper, text) {
  const input = wrapper.find('input');
  input.element.select();
  await input.trigger('paste', clipboard(text));
  await input.setValue(text);
  return input;
}

describe('BaseCurrencyInput', () => {
  it('formats thousands while typing and emits the number', async () => {
    const wrapper = mountInput();
    const input = await type(wrapper, '1234567');

    expect(input.element.value).toBe('1.234.567');
    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted[emitted.length - 1]).toEqual([1234567]);
  });

  it('strips non-numeric characters', async () => {
    const wrapper = mountInput();
    const input = await type(wrapper, '12a3.4b5');

    expect(input.element.value).toBe('12.345');
    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted[emitted.length - 1]).toEqual([12345]);
  });

  it('emits null when cleared', async () => {
    const wrapper = mountInput({ modelValue: 5000 });
    await type(wrapper, '');

    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted[emitted.length - 1]).toEqual([null]);
  });

  it('ignores commas when decimals is 0', async () => {
    const wrapper = mountInput();
    const input = await type(wrapper, '1234,56');

    expect(input.element.value).toBe('123.456');
    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted[emitted.length - 1]).toEqual([123456]);
  });

  it('accepts one decimal comma when decimals > 0', async () => {
    const wrapper = mountInput({ decimals: 2 });
    const input = await type(wrapper, '1234,56');

    expect(input.element.value).toBe('1.234,56');
    const emitted = wrapper.emitted('update:modelValue');
    expect(emitted[emitted.length - 1]).toEqual([1234.56]);
  });

  describe('pasted amounts', () => {
    // Falla si pegar un valor con centavos lo multiplica por 100.
    it.each([
      '$ 1.250.000,00', '1,250,000.00', '1250000.00', '$1.250.000.oo', '1.250.000', '1,250,000',
      "1'250.000", '1’250.000',
    ])('reads "%s" as 1.250.000 in a field without cents', async (text) => {
      const wrapper = mountInput({ modelValue: 9000 });
      const input = await paste(wrapper, text);

      expect(input.element.value).toBe('1.250.000');
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([1250000]);
    });

    // Falla si una celda calculada, con más de 2 decimales, se pega como un número miles de veces más grande.
    it('drops every decimal of a calculated cell in a field without cents', async () => {
      const wrapper = mountInput();
      const input = await paste(wrapper, '33333,3333');

      expect(input.element.value).toBe('33.333');
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([33333]);
    });

    // Falla si un valor copiado de un banco, en dólares o de una celda calculada pierde sus centavos o cambia de tamaño.
    it.each([
      ['1.250.000,50', '1.250.000,50', 1250000.5],
      ['1,250,000.50', '1.250.000,50', 1250000.5],
      ['USD 100.50', '100,50', 100.5],
      ['USD. 50', '50', 50],
      ['1,250,000', '1.250.000', 1250000],
      ['33333,3333', '33.333,33', 33333.33],
      ['1.250,125', '1.250,12', 1250.12],
      ['0,333', '0,33', 0.33],
    ])('reads "%s" as %s in a field with cents', async (text, shown, amount) => {
      const wrapper = mountInput({ decimals: 2 });
      const input = await paste(wrapper, text);

      expect(input.element.value).toBe(shown);
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([amount]);
    });

    // Falla si una devolución pegada pierde el signo.
    it('keeps the sign of a pasted refund', async () => {
      const wrapper = mountInput({ allowNegative: true });
      const input = await paste(wrapper, '-1.250,00');

      expect(input.element.value).toBe('-1.250');
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([-1250]);
    });

    // Falla si pegar sobre una parte del número toma por centavos las cifras del final.
    it('reads a paste over part of the number as typing', async () => {
      const wrapper = mountInput({ modelValue: 1250000 });
      const input = wrapper.find('input');
      input.element.setSelectionRange('1.250.'.length, '1.250.000'.length);
      await input.trigger('paste', clipboard('50'));
      await input.setValue('1.250.50');

      expect(input.element.value).toBe('125.050');
    });

    // Falla si pegar una imagen hace que la próxima tecla se lea como un valor pegado.
    it('keeps typing after a paste without text', async () => {
      const wrapper = mountInput({ modelValue: 1250 });
      wrapper.find('input').element.select();
      await wrapper.find('input').trigger('paste', clipboard(''));
      const input = await type(wrapper, '1.25');

      expect(input.element.value).toBe('125');
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([125]);
    });

    // Falla si, después de pegar, borrar una cifra deja el resto como centavos.
    it('goes back to typing after the paste', async () => {
      const wrapper = mountInput();
      await paste(wrapper, '1.250,00');
      const input = await type(wrapper, '1.25');

      expect(input.element.value).toBe('125');
      expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([125]);
    });
  });

  it('prefills a formatted value from modelValue', () => {
    const wrapper = mountInput({ modelValue: '2616581' });

    expect(wrapper.find('input').element.value).toBe('2.616.581');
  });

  it('reformats when modelValue changes externally', async () => {
    const wrapper = mountInput({ modelValue: 1000 });
    await wrapper.setProps({ modelValue: 2500000 });

    expect(wrapper.find('input').element.value).toBe('2.500.000');
  });

  it('clears the display when modelValue resets to null', async () => {
    const wrapper = mountInput({ modelValue: 1000 });
    await wrapper.setProps({ modelValue: null });

    expect(wrapper.find('input').element.value).toBe('');
  });

  it('exposes its disabled reason on the native input', () => {
    const wrapper = mountInput({
      modelValue: 1000,
      disabled: true,
      disabledReason: 'Desactiva el reparto automático para editar.',
    });

    expect(wrapper.get('input').attributes('title'))
      .toBe('Desactiva el reparto automático para editar.');
  });

  describe('suggestion', () => {
    it('shows the suggestion as placeholder while empty', () => {
      const wrapper = mountInput({ suggestion: 250000 });

      expect(wrapper.find('input').attributes('placeholder')).toBe('250.000');
    });

    it('falls back to the placeholder prop when there is no suggestion', () => {
      const wrapper = mountInput({ placeholder: 'Monto' });

      expect(wrapper.find('input').attributes('placeholder')).toBe('Monto');
    });

    it('shows a zero suggestion without adopting it on focus', async () => {
      const wrapper = mountInput({ suggestion: 0 });
      const input = wrapper.find('input');

      expect(input.attributes('placeholder')).toBe('0');
      await input.trigger('focus');

      expect(input.element.value).toBe('');
      expect(wrapper.emitted('update:modelValue')).toBeFalsy();
    });

    it('adopts the suggestion on focus, selected so typing replaces it', async () => {
      const wrapper = mountInput({ suggestion: 8000 });
      const input = wrapper.find('input');

      await input.trigger('focus');

      expect(input.element.value).toBe('8.000');
      expect(input.element.selectionStart).toBe(0);
      expect(input.element.selectionEnd).toBe('8.000'.length);
      const emitted = wrapper.emitted('update:modelValue');
      expect(emitted[emitted.length - 1]).toEqual([8000]);
    });

    it('does not adopt when a value is already present', async () => {
      const wrapper = mountInput({ modelValue: 5000, suggestion: 8000 });
      const input = wrapper.find('input');

      await input.trigger('focus');

      expect(input.element.value).toBe('5.000');
      expect(wrapper.emitted('update:modelValue')).toBeFalsy();
    });

    it('typing after adoption replaces the adopted value', async () => {
      const wrapper = mountInput({ suggestion: 8000 });
      const input = wrapper.find('input');

      await input.trigger('focus');
      await input.setValue('9500');

      expect(input.element.value).toBe('9.500');
      const emitted = wrapper.emitted('update:modelValue');
      expect(emitted[emitted.length - 1]).toEqual([9500]);
    });
  });
});
