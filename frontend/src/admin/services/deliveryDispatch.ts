import { adminApi } from "./api";

export interface DispatchQueueItem {
  id: string;
  delivery_id: string;
  booking_id: string;
  service_area_id?: string;
  dispatch_mode?: string;
  priority_score: number;
  scheduled_dispatch_at?: string;
  status: "QUEUED" | "SEARCHING" | "CLAIMED" | "EXHAUSTED" | "CANCELLED" | string;
  current_round?: number;
  max_rounds?: number;
  broadcast_radius_km?: number;
  dispatched_at?: string | null;
  claimed_at?: string | null;
  expires_at?: string | null;
  delivery_type?: string;
  pickup_address?: string | null;
  delivery_address?: string | null;
  delivery_status?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface DeliveryLeg {
  id: string;
  booking_id: string;
  delivery_type: string;
  status: string;
  delivery_boy_id: string | null;
  delivery_boy_name: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface StatusHistoryItem {
  id: number | string;
  delivery_id: string;
  from_status: string | null;
  to_status: string;
  actor_type: string;
  actor_id: string;
  reason: string | null;
  metadata?: any;
  created_at: string;
}

export interface DeliveryOffer {
  id: string;
  round_number: number;
  partner_id: string;
  offer_type: string;
  status: string;
  offered_at: string;
  expires_at: string;
  accepted_at: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
}

export interface DeliveryJobDetail {
  id: string;
  booking_id: string;
  delivery_type: string;
  status: string;
  pickup_address: string | null;
  delivery_address: string | null;
  customer_name: string;
  customer_phone: string;
  is_customer_masked: boolean;
  assigned_partner: {
    id: string;
    name: string;
  } | null;
  legs: DeliveryLeg[];
  timeline: StatusHistoryItem[];
  offers: DeliveryOffer[];
  created_at?: string;
  updated_at?: string;
}

export interface GetDispatchQueueParams {
  status?: string;
  q?: string;
  limit?: number;
  offset?: number;
  stuck?: boolean;
}

export interface GetDispatchQueueResponse {
  success: boolean;
  count: number;
  queue: DispatchQueueItem[];
}

export interface GetDeliveryJobDetailResponse {
  success: boolean;
  job: DeliveryJobDetail;
}

export interface DirectAssignResponse {
  success: boolean;
  deliveryId: string;
  partnerId: string;
  status: string;
}

export interface ReassignJobResponse {
  success: boolean;
  deliveryId: string;
  previousPartnerId: string | null;
  newPartnerId: string;
  status: string;
}

export interface CancelJobResponse {
  success: boolean;
  deliveryId: string;
  status: string;
  reason: string;
}

export const deliveryDispatchService = {
  /**
   * Retrieves the current delivery dispatch queue with optional filtering, search, and pagination.
   */
  async getDispatchQueue(params?: GetDispatchQueueParams): Promise<GetDispatchQueueResponse> {
    const queryParams: Record<string, any> = {};
    if (params?.status && params.status !== "ALL") queryParams.status = params.status;
    if (params?.q && params.q.trim()) queryParams.q = params.q.trim();
    if (params?.limit !== undefined) queryParams.limit = params.limit;
    if (params?.offset !== undefined) queryParams.offset = params.offset;
    if (params?.stuck) queryParams.stuck = true;

    const res = await adminApi.get<GetDispatchQueueResponse>("/delivery/dispatch-queue", {
      params: queryParams,
    });
    return res.data;
  },

  /**
   * Retrieves full details, leg correlation, offers, timeline, and customer info for a delivery job.
   */
  async getDeliveryJobDetail(deliveryId: string): Promise<DeliveryJobDetail> {
    const cleanId = deliveryId.trim();
    const res = await adminApi.get<GetDeliveryJobDetailResponse>(`/delivery/jobs/${encodeURIComponent(cleanId)}`);
    return res.data.job;
  },

  /**
   * Directly assigns a delivery job to an eligible delivery partner.
   */
  async assignDeliveryJob(id: string, partnerId: string, notes: string): Promise<DirectAssignResponse> {
    const cleanId = id.trim();
    const res = await adminApi.post<DirectAssignResponse>(
      `/delivery/jobs/${encodeURIComponent(cleanId)}/assign`,
      {
        partnerId: partnerId.trim(),
        notes: notes.trim(),
      }
    );
    return res.data;
  },

  /**
   * Reassigns an active delivery job from an existing partner to a new eligible partner.
   * Superadmin authorization required.
   */
  async reassignDeliveryJob(id: string, newPartnerId: string, reason: string): Promise<ReassignJobResponse> {
    const cleanId = id.trim();
    const res = await adminApi.post<ReassignJobResponse>(
      `/delivery/jobs/${encodeURIComponent(cleanId)}/reassign`,
      {
        newPartnerId: newPartnerId.trim(),
        reason: reason.trim(),
      }
    );
    return res.data;
  },

  /**
   * Cancels a delivery job and releases the assigned partner.
   * Superadmin authorization required.
   */
  async cancelDeliveryJob(id: string, reason: string): Promise<CancelJobResponse> {
    const cleanId = id.trim();
    const res = await adminApi.post<CancelJobResponse>(
      `/delivery/jobs/${encodeURIComponent(cleanId)}/cancel`,
      {
        reason: reason.trim(),
      }
    );
    return res.data;
  },
};
