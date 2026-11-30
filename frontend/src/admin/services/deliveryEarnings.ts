import { adminApi } from "./api";

export interface PayoutSettingsItem {
  id: string;
  outboundFeePaise: number;
  returnFeePaise: number;
  currency: string;
  isActive: boolean;
  createdBy?: string | null;
  createdAt: string;
}

export interface PayoutSettingsResponse {
  success: boolean;
  active: PayoutSettingsItem | null;
  settings: PayoutSettingsItem[];
  maxFeePaise: number;
  configured: boolean;
}

export interface UpdatePayoutSettingsPayload {
  outbound_fee_paise: number;
  return_fee_paise: number;
  currency?: string;
}

export interface DeliveryEarningRow {
  id: string;
  partnerId: string;
  partnerName?: string;
  deliveryId: string;
  deliveryType: "OUTBOUND" | "RETURN" | string;
  amountPaise: number;
  status: "PENDING" | "APPROVED" | "PAID" | "VOID" | string;
  settingsId: string;
  accruedAt: string;
  approvedBy?: string | null;
  approvedAt?: string | null;
  paidAt?: string | null;
  paidReference?: string | null;
  voidReason?: string | null;
}

export interface ListEarningsParams {
  partner_id?: string;
  status?: string;
  delivery_type?: string;
  date_from?: string;
  date_to?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ListEarningsResponse {
  success: boolean;
  total: number;
  limit: number;
  offset: number;
  earnings: DeliveryEarningRow[];
}

export interface StatusTotal {
  count: number;
  total_paise: number;
}

export interface PartnerTotal {
  partnerId: string;
  partnerName: string;
  count: number;
  pendingPaise: number;
  approvedPaise: number;
  paidPaise: number;
}

export interface EarningsSummaryResponse {
  success: boolean;
  totals_by_status: Record<string, StatusTotal>;
  per_partner: PartnerTotal[];
}

export interface AccrueResponse {
  success: boolean;
  created_count: number;
  message: string;
}

export interface BatchActionResponse {
  success: boolean;
  action: string;
  updated_count: number;
  message: string;
}

/**
 * Formats integer paise into an Indian Rupee string (e.g., 5000 paise -> "₹50.00").
 * Guaranteed to operate on integer numbers, never raw floats.
 */
export function formatPaiseAsINR(paise: number): string {
  const safePaise = Math.round(Number(paise) || 0);
  const rupees = safePaise / 100;
  return `₹${rupees.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/**
 * Parses a rupee string into integer paise strictly without floating point arithmetic.
 * Enforces maximum 2 decimal places.
 * Accepts: "50", "50.5", "50.50", "0.25".
 * Rejects: negative numbers, more than 2 decimal digits (e.g. "50.123"), non-numeric strings, empty inputs.
 * Returns null if invalid or exceeding optional maxPaise limit.
 */
export function parseRupeesToPaise(input: string, maxPaise?: number): number | null {
  const clean = (input || "").trim();
  if (!clean) return null;
  // Match non-negative numbers with optional max 2 decimals
  const match = clean.match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) return null;

  const whole = parseInt(match[1], 10);
  const fracStr = (match[2] || "").padEnd(2, "0");
  const frac = parseInt(fracStr, 10);

  if (isNaN(whole) || isNaN(frac)) return null;

  const totalPaise = whole * 100 + frac;
  if (totalPaise <= 0) return null;
  if (maxPaise !== undefined && totalPaise > maxPaise) return null;

  return totalPaise;
}

export const deliveryEarningsService = {
  // Payout Settings
  async getPayoutSettings(): Promise<PayoutSettingsResponse> {
    const response = await adminApi.get<PayoutSettingsResponse>("/delivery/earnings/settings");
    return response.data;
  },

  async updatePayoutSettings(payload: UpdatePayoutSettingsPayload): Promise<{ success: boolean; settings: PayoutSettingsItem; message: string }> {
    const response = await adminApi.put<{ success: boolean; settings: PayoutSettingsItem; message: string }>(
      "/delivery/earnings/settings",
      payload
    );
    return response.data;
  },

  // Accrual (Superadmin only)
  async accrueEarnings(): Promise<AccrueResponse> {
    const response = await adminApi.post<AccrueResponse>("/delivery/earnings/accrue");
    return response.data;
  },

  // Ledger & Summary
  async listEarnings(params?: ListEarningsParams): Promise<ListEarningsResponse> {
    const response = await adminApi.get<ListEarningsResponse>("/delivery/earnings", {
      params: {
        limit: params?.limit ?? 50,
        offset: params?.offset ?? 0,
        partner_id: params?.partner_id || undefined,
        status: params?.status === "ALL" ? undefined : params?.status,
        delivery_type: params?.delivery_type === "ALL" ? undefined : params?.delivery_type,
        date_from: params?.date_from || undefined,
        date_to: params?.date_to || undefined,
        q: params?.q?.trim() || undefined,
      },
    });
    return response.data;
  },

  async getEarningsSummary(partnerId?: string): Promise<EarningsSummaryResponse> {
    const response = await adminApi.get<EarningsSummaryResponse>("/delivery/earnings/summary", {
      params: { partner_id: partnerId || undefined },
    });
    return response.data;
  },

  async getPartnerLedger(partnerId: string, limit = 50, offset = 0): Promise<ListEarningsResponse> {
    const response = await adminApi.get<ListEarningsResponse>(
      `/delivery/earnings/partner/${encodeURIComponent(partnerId)}`,
      { params: { limit, offset } }
    );
    return response.data;
  },

  // Batch Status Transitions
  async approveEarnings(ids: string[]): Promise<BatchActionResponse> {
    const response = await adminApi.post<BatchActionResponse>("/delivery/earnings/approve", { ids });
    return response.data;
  },

  async markPaid(ids: string[], paidReference: string): Promise<BatchActionResponse> {
    const response = await adminApi.post<BatchActionResponse>("/delivery/earnings/mark-paid", {
      ids,
      paid_reference: paidReference.trim(),
    });
    return response.data;
  },

  async voidEarnings(ids: string[], voidReason: string): Promise<BatchActionResponse> {
    const response = await adminApi.post<BatchActionResponse>("/delivery/earnings/void", {
      ids,
      void_reason: voidReason.trim(),
    });
    return response.data;
  },
};
