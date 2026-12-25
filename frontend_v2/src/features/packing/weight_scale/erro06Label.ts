import type { Product } from '../../../types/api';

export function erro06LabelErrors(product: Product, po: string, weightLimitsMessage: string): string[] {
  const requiredFields: [string | undefined, string][] = [
    [product.upc, 'UPC'],
    [product.item_name, 'SKU'],
    [product.mfr_pn, 'Supplier P/N'],
    [po, 'PO Number'],
    [product.revision, 'Revision'],
    [product.product_desc, 'SKU Description'],
  ];
  const errors = requiredFields.filter(([value]) => !value?.trim()).map(([, label]) => label);
  if (!Number.isInteger(product.packed_qty) || product.packed_qty <= 0) {
    errors.push('QTY');
  }
  const { min_weight: min, max_weight: max } = product;
  if (min == null || max == null || !Number.isFinite(min) || !Number.isFinite(max) || min < 0 || min > max) {
    errors.push(weightLimitsMessage);
  }
  return errors;
}
