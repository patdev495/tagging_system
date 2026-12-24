import { defineComponent, ref, shallowRef } from 'vue';
import { mount } from '@vue/test-utils';
import { createI18n } from 'vue-i18n';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { useJobOrderWorkflow } from './useJobOrderWorkflow';
import packingApi from '../api';
import jobOrderApi from '../../job_order/api';
import type { Product } from '../../../types/api';

vi.mock('../api', () => ({
  default: {
    getLastCarton: vi.fn(),
    getItemSNConflicts: vi.fn(),
  },
}));

vi.mock('../../job_order/api', () => ({
  default: {
    getJobOrderDetails: vi.fn(),
  },
}));

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: { en: { packing: { switch_slot_confirm: 'Switch slot?' } } },
});

describe('useJobOrderWorkflow', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal('confirm', vi.fn(() => true));
  });

  it('defaults the editable UI scan pattern to AS', () => {
    const currentProduct = ref(null);
    const workflowRef = shallowRef<ReturnType<typeof useJobOrderWorkflow> | null>(null);

    mount(defineComponent({
      setup() {
        workflowRef.value = useJobOrderWorkflow({
          system: { showNotification: vi.fn() },
          currentProduct,
          focusScan: vi.fn(),
          checkTemplateExists: vi.fn(),
          startPolling: vi.fn(),
          stopPolling: vi.fn(),
          playScanAlert: vi.fn(),
        });
        return {};
      },
      template: '<div />',
    }), { global: { plugins: [i18n] } });

    expect(workflowRef.value!.snPattern.value).toBe('AS');
  });

  it('resets a restored scan pattern to AS after loading a job order', async () => {
    const currentProduct = ref(null);
    const workflowRef = shallowRef<ReturnType<typeof useJobOrderWorkflow> | null>(null);
    vi.mocked(jobOrderApi.getJobOrderDetails).mockResolvedValue({
      data: { job_order: 'JO-DEFAULT-AS', product: null, slots: [] },
    } as any);

    mount(defineComponent({
      setup() {
        workflowRef.value = useJobOrderWorkflow({
          system: { showNotification: vi.fn() },
          currentProduct,
          focusScan: vi.fn(),
          checkTemplateExists: vi.fn(),
          startPolling: vi.fn(),
          stopPolling: vi.fn(),
          playScanAlert: vi.fn(),
        });
        return {};
      },
      template: '<div />',
    }), { global: { plugins: [i18n] } });

    const workflow = workflowRef.value!;
    workflow.snPattern.value = '';
    workflow.inputJobOrder.value = 'JO-DEFAULT-AS';

    await workflow.submitJobOrder();

    expect(workflow.snPattern.value).toBe('AS');
  });

  it('keeps a resumed, verified carton waiting for the next-carton action without switching slots', async () => {
    const currentProduct = ref({ id: 1, item_name: 'UI Cable', packed_qty: 20 } as any);
    const workflowRef = shallowRef<ReturnType<typeof useJobOrderWorkflow> | null>(null);
    vi.mocked(jobOrderApi.getJobOrderDetails).mockResolvedValue({
      data: {
        job_order: 'JO-CURRENT',
        product: currentProduct.value,
        slots: [{ id: 101, status: 'PENDING', carton_sn: 'CN26095200001' }],
      },
    } as any);

    mount(defineComponent({
      setup() {
        workflowRef.value = useJobOrderWorkflow({
          system: { showNotification: vi.fn() },
          currentProduct,
          focusScan: vi.fn(),
          checkTemplateExists: vi.fn(),
          startPolling: vi.fn(),
          stopPolling: vi.fn(),
          playScanAlert: vi.fn(),
        });
        return {};
      },
      template: '<div />',
    }), { global: { plugins: [i18n] } });

    const workflow = workflowRef.value!;
    workflow.jobOrder.value = 'JO-CURRENT';
    workflow.scannedItems.value = ['ITEM-FROM-VERIFIED-CARTON'];
    workflow.awaitingNext.value = true;

    await workflow.enterScanning();

    expect(globalThis.confirm).not.toHaveBeenCalled();
    expect(workflow.selectedSlotId.value).toBeNull();
    expect(workflow.scannedItems.value).toEqual(['ITEM-FROM-VERIFIED-CARTON']);
  });

  it('defaults the editable rescan pattern to AS for UI cartons', () => {
    const currentProduct = ref(null);
    const workflowRef = shallowRef<ReturnType<typeof useJobOrderWorkflow> | null>(null);
    vi.stubGlobal('scrollTo', vi.fn());

    mount(defineComponent({
      setup() {
        workflowRef.value = useJobOrderWorkflow({
          system: { showNotification: vi.fn() },
          currentProduct,
          focusScan: vi.fn(),
          checkTemplateExists: vi.fn(),
          startPolling: vi.fn(),
          stopPolling: vi.fn(),
          playScanAlert: vi.fn(),
        });
        return {};
      },
      template: '<div />',
    }), { global: { plugins: [i18n] } });

    const workflow = workflowRef.value!;
    workflow.handleRescan({
      carton_sn: 'CN260900001',
      job_order: 'JO-UI-1',
      carton_origin: 'VN',
      product: { id: 1, item_name: 'UI Cable', packed_qty: 20 },
    } as any);

    expect(workflow.snPattern.value).toBe('AS');
  });

  it.each([
    {
      scenario: 'adds separate serials and skips blank lines',
      pasted: 'AS001\r\n\r\nAS002',
      scanned: ['AS001', 'AS002'],
      invalid: [],
      overflow: [],
    },
    {
      scenario: 'rejects a duplicate serial',
      pasted: 'AS001\nAS001',
      scanned: ['AS001'],
      invalid: ['AS001'],
      overflow: [],
    },
    {
      scenario: 'rejects a serial with the wrong prefix',
      pasted: 'AS001\nZZ002',
      scanned: ['AS001'],
      invalid: ['ZZ002'],
      overflow: [],
    },
    {
      scenario: 'keeps extra serials out of a full carton',
      pasted: 'AS001\nAS002\nAS003',
      scanned: ['AS001', 'AS002'],
      invalid: [],
      overflow: ['AS003'],
    },
  ])('submitting a pasted list $scenario', async ({ pasted, scanned, invalid, overflow }) => {
    const currentProduct = ref<Product>({
      id: 1, customer_id: 1, item_name: 'UI Cable', packed_qty: 2,
      allow_partial: 0, template_type: 'standard',
    });
    const workflowRef = shallowRef<ReturnType<typeof useJobOrderWorkflow> | null>(null);
    vi.mocked(packingApi.getItemSNConflicts, { partial: true }).mockResolvedValue({
      data: { item_sn: 'AS001', conflicts: [] },
    });

    const wrapper = mount(defineComponent({
      setup() {
        workflowRef.value = useJobOrderWorkflow({
          system: { showNotification: vi.fn() },
          currentProduct,
          focusScan: vi.fn(),
          checkTemplateExists: vi.fn(),
          startPolling: vi.fn(),
          stopPolling: vi.fn(),
          playScanAlert: vi.fn(),
        });
        return {};
      },
      template: '<div />',
    }), { global: { plugins: [i18n] } });

    try {
      const workflow = workflowRef.value!;
      workflow.jobOrder.value = 'JO-TEST';
      workflow.scanBuffer.value = pasted;
      await workflow.handleScan();

      expect(workflow.scannedItems.value).toEqual(scanned);
      expect(workflow.invalidScans.value.map(({ sn }) => sn)).toEqual(invalid);
      expect(workflow.overflowScans.value.map(({ sn }) => sn)).toEqual(overflow);
    } finally {
      wrapper.unmount();
    }
  });
});
