import { adminApi } from "./api";
import {
  deliveryPartnersService,
  DeliveryPartnerDetail,
  DeliveryPartnerDocument,
  DeliveryPartnerKycDetail,
  DeliveryPartnerListItem,
  ListDeliveryPartnersParams,
  ListDeliveryPartnersResponse,
  ApproveKycResponse,
} from "./deliveryPartners";

export type {
  DeliveryPartnerDetail,
  DeliveryPartnerDocument,
  DeliveryPartnerKycDetail,
  DeliveryPartnerListItem,
  ListDeliveryPartnersParams,
  ListDeliveryPartnersResponse,
  ApproveKycResponse,
};

export interface KycSummary {
  total_active?: number;
  counts?: Record<string, number>;
  by_status?: Record<string, number>;
  pending_count?: number;
  oldest_pending_submitted_at: string | null;
}

export const KYC_REJECTION_REASON_SENTENCES: Record<string, string> = {
  blurry_or_unreadable_photo: "Photo is blurry or unreadable",
  name_mismatch: "Name does not match official government records",
  expired_document: "Document has expired",
  missing_document: "Required document or page is missing",
  other: "Application details require correction",
};

export const KYC_REJECTION_REASONS = [
  { code: "blurry_or_unreadable_photo", label: "Photo is blurry or unreadable" },
  { code: "name_mismatch", label: "Name does not match official government records" },
  { code: "expired_document", label: "Document has expired" },
  { code: "missing_document", label: "Required document or page is missing" },
  { code: "other", label: "Application details require correction" },
] as const;

export type KycRejectionReasonCode = (typeof KYC_REJECTION_REASONS)[number]["code"];

export interface ListKycApplicationsParams {
  limit?: number;
  offset?: number;
  kyc_status?: string;
  q?: string;
}

export const deliveryKycService = {
  // Summary endpoint for counters and SLA tracking
  async getKycSummary(): Promise<KycSummary> {
    const response = await adminApi.get<{ success: boolean; summary?: KycSummary; data?: KycSummary }>("/delivery/kyc/summary");
    return response.data.summary ?? response.data.data ?? {
      counts: {},
      pending_count: 0,
      oldest_pending_submitted_at: null,
    };
  },

  // List applications (proxies to delivery-partners with kyc_status filter; backend hides DELETED by default)
  async listKycApplications(params?: ListKycApplicationsParams): Promise<ListDeliveryPartnersResponse> {
    return deliveryPartnersService.getDeliveryPartners({
      limit: params?.limit ?? 20,
      offset: params?.offset ?? 0,
      q: params?.q,
      kyc_status: params?.kyc_status,
    });
  },

  // Partner detail via the new KYC detail endpoint
  async getPartnerDetail(partnerId: string): Promise<DeliveryPartnerDetail> {
    const response = await adminApi.get<{ success: boolean; data: DeliveryPartnerDetail }>(
      `/delivery/kyc/${encodeURIComponent(partnerId)}`
    );
    return response.data.data;
  },

  // Approve partner KYC
  async approveKyc(partnerId: string): Promise<ApproveKycResponse> {
    return deliveryPartnersService.approvePartnerKyc(partnerId);
  },

  // Reject partner KYC with readable plain-language sentence + code and optional admin note
  async rejectKyc(partnerId: string, reasonCode: KycRejectionReasonCode, note?: string): Promise<{ success: boolean; message: string }> {
    const readableText = KYC_REJECTION_REASON_SENTENCES[reasonCode] || reasonCode;
    const cleanNote = note?.trim();
    const formattedReason = cleanNote
      ? `${readableText} [${reasonCode}]: ${cleanNote}`
      : `${readableText} [${reasonCode}]`;
    return deliveryPartnersService.rejectPartnerKyc(partnerId, formattedReason);
  },

  // Blob preview for documents (object URLs must be revoked upon closing modal/panel)
  async previewDocumentBlob(partnerId: string, documentId: string): Promise<Blob> {
    return deliveryPartnersService.previewKycDocumentBlob(partnerId, documentId);
  },
};
