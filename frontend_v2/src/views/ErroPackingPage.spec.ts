import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { createMemoryHistory, createRouter } from 'vue-router';
import { AxiosHeaders } from 'axios';
import api from '../core/api';
import type { ErroJobOrderResolution } from '../types/api';
import ErroPackingPage from './ErroPackingPage.vue';

const jobOrder: ErroJobOrderResolution = {
  job_order: '1234567',
  factory_part_number: '1LAX0091C2U006MAAP',
  customer_ref: '2M21-00508-0002H',
  total_qty: 190,
  planned_cartons: 1,
  packed_cartons_count: 0,
  name_mismatch: false,
  product: {
    id: 1, customer_id: 2, item_name: '2M21-00508-0002H', template_type: 'erro_06',
    packed_qty: 190, allow_partial: 0, upc: '852582006785', mfr_pn: 'NYS5998',
    revision: 'B', product_desc: 'CAT5E CABLE', min_weight: 4.9, max_weight: 5.1, target_weight: 5,
  },
};

async function openProductionRun(resolution: ErroJobOrderResolution, templateExists: boolean | Promise<boolean> = true) {
  const sendCarton = vi.fn((_payload: string) => ({ id: 12, carton_sn: 'K6BK0001', btxml: '<XMLScript />' }));
  api.defaults.adapter = async (config) => {
    let data: unknown;
    switch (config.url) {
      case '/job-orders/resolve-erro-job-order': data = resolution; break;
      case '/products/1/next-sn': data = { next_sn: 'K6BK0001', date_code: '261119' }; break;
      case '/cartons/weigh-pack': data = sendCarton(config.data); break;
      case '/print/carton/12/status': data = {}; break;
      case '/print/whoami': data = { ip: '127.0.0.1' }; break;
      default: throw new Error(`Unexpected backend request: ${config.url}`);
    }
    return { data, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config };
  };
  const printLabel = vi.fn(() => Response.json({ status: 'success' }));
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    switch (new URL(url).pathname) {
      case '/check-file': return Response.json({ exists: await templateExists });
      case '/scale/status': return Response.json({ connected: true, is_streaming: true });
      case '/scale/current': return Response.json({ weight: 5, unit: 'kg', is_stable: true });
      case '/print': return printLabel();
      default: throw new Error(`Unexpected Print Agent request: ${url}`);
    }
  }));
  localStorage.setItem('ny_packing_settings', JSON.stringify({ printMode: 'local' }));
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: ErroPackingPage }, { path: '/admin', redirect: '/' }],
  });
  await router.push('/');
  const page = mount(ErroPackingPage, { global: { plugins: [router] } });
  try {
    await page.get('form input').setValue(resolution.job_order);
    await page.get('form').trigger('submit');
    await flushPromises();
    await page.get('input#batch-po').setValue('PO-123');
    await page.get('form').trigger('submit');
    await vi.waitFor(() => expect(page.text()).toContain('5.000'));
  } catch (error) {
    page.unmount();
    throw error;
  }
  return { page, sendCarton, printLabel };
}

describe('Erro 06 Production Run', () => {
  const adapter = api.defaults.adapter;

  afterEach(() => {
    api.defaults.adapter = adapter;
    vi.unstubAllGlobals();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('both the print button and F9 block an Erro 06 Carton with missing Revision', async () => {
    const { page, sendCarton, printLabel } = await openProductionRun({
      ...jobOrder, product: { ...jobOrder.product, revision: ' ' },
    });
    try {
      expect(page.get('[data-testid="preview-errors"]').text()).toContain('Revision');
      const button = page.findAll('button').find((item) => item.text().includes('KIỂM TRA XEM TRƯỚC'));
      expect(button?.attributes('disabled')).toBeDefined();
      await button?.trigger('click');
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F9' }));
      await flushPromises();
      expect(sendCarton).not.toHaveBeenCalled();
      expect(printLabel).not.toHaveBeenCalled();
    } finally {
      page.unmount();
    }
  });

  it('does not allocate an Erro 06 Carton via F9 while the local Template File is missing', async () => {
    const { page, sendCarton, printLabel } = await openProductionRun(jobOrder, false);
    try {
      const button = page.findAll('button').find((item) => item.text().includes('THIẾU FILE MẪU'));
      expect(button?.attributes('disabled')).toBeDefined();
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F9' }));
      await flushPromises();
      expect(sendCarton).not.toHaveBeenCalled();
      expect(printLabel).not.toHaveBeenCalled();
    } finally {
      page.unmount();
    }
  });

  it('waits for the local Template File check before allocating an Erro 06 Carton', async () => {
    let resolveTemplate!: (exists: boolean) => void;
    const template = new Promise<boolean>((resolve) => { resolveTemplate = resolve; });
    const { page, sendCarton, printLabel } = await openProductionRun(jobOrder, template);
    try {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F9' }));
      await flushPromises();
      expect(sendCarton).not.toHaveBeenCalled();
      resolveTemplate(false);
      await flushPromises();
      expect(sendCarton).not.toHaveBeenCalled();
      expect(printLabel).not.toHaveBeenCalled();
    } finally {
      resolveTemplate(false);
      page.unmount();
    }
  });

  it.each(['print button', 'F9'])('prints a ready Erro 06 Carton once via %s', async (action) => {
    const { page, sendCarton, printLabel } = await openProductionRun(jobOrder);
    const pressF9 = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'F9' }));
    try {
      const button = page.findAll('button').find((item) => item.text().includes('CÂN & IN TEM ERRO'))!;
      expect(button.isVisible()).toBe(true);
      if (action === 'F9') {
        pressF9();
        pressF9();
      } else {
        const click = button.trigger('click');
        pressF9();
        await click;
      }
      await flushPromises();
      expect(sendCarton).toHaveBeenCalledExactlyOnceWith(expect.stringContaining('"po_number":"PO-123"'));
      expect(printLabel).toHaveBeenCalledTimes(1);
    } finally {
      page.unmount();
    }
  });
});
