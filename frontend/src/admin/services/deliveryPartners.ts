import { adminApi } from "./api";

export interface DeliveryPartnerListItem {
  id: string;
  name: string;
  email: string;
  phone: string;
  vehicle_type: string;
  vehicle_registration_number: string | null;
  status: string;
  is_online: boolean;
  is_busy: boolean;
  created_at: string;
  updated_at: string;
  kyc_status: string;
}

export interface DeliveryPartnerDocument {
  id: string;
  document_type: string;
  file_name: string;
  mime_type: string;
  file_size: number;
  is_verified: boolean;
  preview_url: string;
  created_at: string | null;
}

export interface DeliveryPartnerKycDetail {
  status: string;
  pan_number_masked: string | null;
  aadhaar_number_masked: string | null;
  driving_license_number_masked: string | null;
  bank_account_number_masked: string | null;
  bank_ifsc_code: string | null;
  bank_account_holder_name: string | null;
  submitted_at: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
}

export interface DeliveryPartnerDetail {
  id: string;
  name: string;
  email: string;
  phone: string;
  address: string | null;
  vehicle_type: string;
  vehicle_registration_number: string | null;
  status: string;
  is_online: boolean;
  is_busy: boolean;
  rating: number | null;
  completed_deliveries: number;
  created_at: string;
  updated_at: string;
  kyc: DeliveryPartnerKycDetail;
  documents: DeliveryPartnerDocument[];
}

export interface ListDeliveryPartnersParams {
  limit?: number;
  offset?: number;
  q?: string;
  status?: string;
  kyc_status?: string;
}

export interface ListDeliveryPartnersResponse {
  success: boolean;
  total: number;
  limit: number;
  offset: number;
  data: DeliveryPartnerListItem[];
}

export interface ApproveKycResponse {
  success: boolean;
  message: string;
  data: {
    partner_id: string;
    status: string;
    kyc_status: string;
    setup_token?: string;
    setup_token_expires_at?: string;
  };
}

export function isSuperAdminUser(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const userStr = localStorage.getItem("payent:admin:current_user");
    if (userStr) {
      const u = JSON.parse(userStr);
      if (u?.role && ["admin", "superadmin"].includes(String(u.role).toLowerCase())) {
        return true;
      }
    }
    const token = localStorage.getItem("payent:admin:token");
    if (token && token.includes(".")) {
      const parts = token.split(".");
      if (parts.length >= 2) {
        const payloadJson = atob(parts[1].replace(/-/g, "+").replace(/_/g, "/"));
        const claims = JSON.parse(payloadJson);
        if (claims?.role && ["admin", "superadmin"].includes(String(claims.role).toLowerCase())) {
          return true;
        }
      }
    }
  } catch {}
  return false;
}

export const deliveryPartnersService = {
  async getDeliveryPartners(params?: ListDeliveryPartnersParams): Promise<ListDeliveryPartnersResponse> {
    const response = await adminApi.get<ListDeliveryPartnersResponse>("/delivery-partners", {
      params: {
        limit: params?.limit ?? 20,
        offset: params?.offset ?? 0,
        q: params?.q?.trim() || undefined,
        status: params?.status === "ALL" ? undefined : params?.status,
        kyc_status: params?.kyc_status === "ALL" ? undefined : params?.kyc_status,
      },
    });
    return response.data;
  },

  async getDeliveryPartnerDetail(partnerId: string): Promise<DeliveryPartnerDetail> {
    const response = await adminApi.get<{ success: boolean; data: DeliveryPartnerDetail }>(
      `/delivery-partners/${encodeURIComponent(partnerId)}`
    );
    return response.data.data;
  },

  async approvePartnerKyc(partnerId: string): Promise<ApproveKycResponse> {
    const response = await adminApi.post<ApproveKycResponse>(
      `/delivery-partners/${encodeURIComponent(partnerId)}/kyc/approve`
    );
    return response.data;
  },

  async rejectPartnerKyc(partnerId: string, reason: string): Promise<{ success: boolean; message: string }> {
    const response = await adminApi.post<{ success: boolean; message: string }>(
      `/delivery-partners/${encodeURIComponent(partnerId)}/kyc/reject`,
      { rejection_reason: reason.trim() }
    );
    return response.data;
  },

  async deleteDeliveryPartner(partnerId: string, reason: string, confirmPartnerId?: string): Promise<{ success: boolean; message: string }> {
    const response = await adminApi.post<{ success: boolean; message: string }>(
      `/delivery-partners/${encodeURIComponent(partnerId)}/delete`,
      {
        reason: reason.trim(),
        confirmPartnerId: confirmPartnerId?.trim() || partnerId.trim(),
      }
    );
    return response.data;
  },

  async previewKycDocumentBlob(partnerId: string, documentId: string): Promise<Blob> {
    const response = await adminApi.get(
      `/delivery-partners/${encodeURIComponent(partnerId)}/documents/${encodeURIComponent(documentId)}`,
      { responseType: "blob" }
    );
    return response.data;
  },
};
