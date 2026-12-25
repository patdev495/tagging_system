import { ref, computed, type Ref } from 'vue';
import { isAxiosError } from 'axios';
import i18n from '../../../../i18n';
import packingApi from '../../api';
import printApi from '../../../print/api';
import { evaluateScaleTolerance, type ScaleToleranceResult } from '../../utils/scaleTolerance';
import type { Product, Carton, ScaleReading, ScaleStatus } from '../../../../types/api';
import { erro06LabelErrors } from '../erro06Label';

export interface WeighAndPrintSettings {
  agentUrl?: string;
  printerName?: string;
  templatePath?: string;
  stationId?: string;
  localTemplateDir?: string;
}

export interface UseWeighAndPrintOptions {
  selectedProduct: Ref<Product | null>;
  activeJobOrder?: Ref<string>;
  activePO: Ref<string>;
  activeLot: Ref<string>;
  isAgentOnline: Ref<boolean>;
  scaleReading: Ref<ScaleReading>;
  scaleStatus: Ref<ScaleStatus>;
  advanceSequence: () => void;
  notify?: (message: string, type: 'info' | 'success' | 'warning' | 'error') => void;
  getSettings?: () => WeighAndPrintSettings;
  openProductModal?: () => void;
  openBatchModal?: () => void;
}

export function useWeighAndPrint(options: UseWeighAndPrintOptions) {
  const t = i18n.global.t;
  const {
    selectedProduct,
    activeJobOrder,
    activePO,
    isAgentOnline,
    scaleReading,
    scaleStatus,
    advanceSequence,
    notify,
    getSettings = (): WeighAndPrintSettings => ({}),
    openProductModal,
    openBatchModal,
  } = options;

  const isPrinting = ref(false);
  const sessionPackedCount = ref<number>(
    Number(sessionStorage.getItem('erro_session_count') || '0')
  );
  const lastPackedCarton = ref<Carton | null>(null);

  const showToleranceErrorModal = ref(false);
  const toleranceErrorDetails = ref<{
    status: string;
    title: string;
    message: string;
    currentWeight: number;
    minWeight: number;
    maxWeight: number;
  } | null>(null);

  const toleranceResult = computed<ScaleToleranceResult>(() => {
    return evaluateScaleTolerance({
      isConnected: isAgentOnline.value && scaleStatus.value.connected,
      currentWeight: scaleReading.value.weight,
      isStable: scaleReading.value.is_stable,
      product: selectedProduct.value,
    });
  });

  const getToleranceTitle = (status: string) => {
    switch (status) {
      case 'UNDERWEIGHT': return t('erro.underweight_title');
      case 'OVERWEIGHT': return t('erro.overweight_title');
      case 'UNSTABLE': return t('erro.unstable_title');
      case 'NO_PRODUCT': return t('erro.no_product_title');
      case 'AGENT_OFFLINE': return t('erro.agent_offline_title');
      case 'DISCONNECTED': return t('erro.scale_disconnected_title');
      default: return t('erro.tolerance_title');
    }
  };

  const getToleranceMessage = (status: string) => {
    const key = ({ DISCONNECTED: 'disconnected_message', UNSTABLE: 'unstable_message', UNDERWEIGHT: 'underweight_message', OVERWEIGHT: 'overweight_message', READY: 'ready_message' } as Record<string, string>)[status];
    return t(`erro.${key || 'tolerance_title'}`);
  };

  const calculateGaugePercent = (weight: number, target: number) => {
    if (!target || target <= 0) return 0;
    const pct = (weight / target) * 100;
    return Math.min(Math.max(pct, 0), 100);
  };

  const triggerWeighAndPrint = async () => {
    if (isPrinting.value) return;
    const product = selectedProduct.value;
    if (!product) {
      notify?.(t('erro.choose_product'), 'warning');
      openProductModal?.();
      return;
    }

    const isTem2 = product.template_type === 'erro_02';
    const isTem3 = product.template_type === 'erro_03';
    const isTem5 = product.template_type === 'erro_05';
    const isErro06 = product.template_type === 'erro_06';
    const po = activePO.value?.trim() || '';
    if (!isTem2 && !isTem3 && !isTem5 && !po) {
      notify?.(t('erro.po_required_placeholder'), 'warning');
      openBatchModal?.();
      return;
    }

    if (isErro06) {
      const errors = erro06LabelErrors(product, po, t('erro.erro_06_weight_limits'));
      if (errors.length) {
        notify?.(t('erro.cannot_print_missing', { fields: errors.join(', ') }), 'warning');
        return;
      }
    }

    if (!toleranceResult.value.canPrint) {
      toleranceErrorDetails.value = {
        status: toleranceResult.value.status,
        title: getToleranceTitle(toleranceResult.value.status),
        message: getToleranceMessage(toleranceResult.value.status),
        currentWeight: scaleReading.value.weight,
        minWeight: product.min_weight ?? 0.150,
        maxWeight: product.max_weight ?? 0.200,
      };
      showToleranceErrorModal.value = true;
      return;
    }

    isPrinting.value = true;
    const currentWeight = scaleReading.value.weight;
    const settings = getSettings();

    try {
      // 1. Call Backend API to allocate the next Erro serial number and generate BTXML.
      const res = await packingApi.weighPackCarton({
        product_id: product.id,
        weight: currentWeight,
        job_order: activeJobOrder?.value?.trim() || undefined,
        po_number: isTem2 ? undefined : (po || undefined),
        lot_number: undefined,
        printer_name: settings.printerName || undefined,
        template_path: settings.templatePath || undefined,
        station_id: settings.stationId || undefined,
      });

      const newCarton = res.data;
      const btxmlContent = newCarton.btxml;

      if (!btxmlContent) {
        throw new Error('Backend did not return BTXML payload');
      }

      // 2. Send BTXML to Print Agent
      const agentUrl = settings.agentUrl || 'http://127.0.0.1:8080';
      const printResult = await printApi.agentPrint(
        agentUrl,
        btxmlContent,
        settings.printerName || undefined,
        settings.localTemplateDir || undefined
      );

      // If PDF export, trigger automatic download / view
      if (printResult?.type === 'pdf' && printResult?.data) {
        const link = document.createElement('a');
        link.href = `data:application/pdf;base64,${printResult.data}`;
        link.download = `${newCarton.carton_sn || 'label'}.pdf`;
        link.click();
      }

      // 3. Confirm SUCCESS status on backend
      try {
        await printApi.updateCartonStatus(newCarton.id, 'SUCCESS');
        newCarton.status = 'SUCCESS';
      } catch (e) {
        console.warn('Status confirmation warning:', e);
      }

      // 4. Update session and last carton
      lastPackedCarton.value = newCarton;
      sessionPackedCount.value += 1;
      sessionStorage.setItem('erro_session_count', String(sessionPackedCount.value));

      // 5. Advance serial number counter
      advanceSequence();

      notify?.(t('erro.print_success', { sn: newCarton.carton_sn }), 'success');
    } catch (err: unknown) {
      if (isErro06 && isAxiosError<{ error?: string }>(err) && err.response?.status === 400) {
        const message = err.response.data?.error;
        if (typeof message === 'string' && message) {
          notify?.(message, 'error');
          return;
        }
      }
      console.error('Erro print failed:', err);
      notify?.(t('erro.print_failed'), 'error');
    } finally {
      isPrinting.value = false;
    }
  };

  const resetSessionCount = () => {
    if (confirm(t('erro.confirm_reset_counter'))) {
      sessionPackedCount.value = 0;
      sessionStorage.setItem('erro_session_count', '0');
    }
  };

  return {
    isPrinting,
    sessionPackedCount,
    lastPackedCarton,
    showToleranceErrorModal,
    toleranceErrorDetails,
    toleranceResult,
    calculateGaugePercent,
    triggerWeighAndPrint,
    resetSessionCount,
    getToleranceTitle,
  };
}
