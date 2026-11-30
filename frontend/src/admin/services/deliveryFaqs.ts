import { adminApi } from "./api";

export interface DeliveryFaq {
  id: string;
  category: string;
  question: string;
  answer: string;
  sortOrder: number;
  isPublished: boolean;
  language: string;
  createdAt: string;
  updatedAt: string;
}

export interface ListFaqsParams {
  category?: string;
  published?: string;
  language?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ListFaqsResponse {
  success: boolean;
  count: number;
  total: number;
  limit: number;
  offset: number;
  faqs: DeliveryFaq[];
}

export interface CreateFaqPayload {
  category: string;
  question: string;
  answer: string;
  sortOrder?: number;
  isPublished?: boolean;
  language?: string;
}

export interface UpdateFaqPayload {
  category?: string;
  question?: string;
  answer?: string;
  sortOrder?: number;
  isPublished?: boolean;
  language?: string;
}

export interface ReorderItem {
  id: string;
  sortOrder: number;
}

export const DELIVERY_FAQ_CATEGORIES = [
  "ONBOARDING",
  "EARNINGS",
  "DISPATCH_ORDERS",
  "GEAR_SAFETY",
  "APP_NAVIGATION",
  "GENERAL",
] as const;

export const deliveryFaqsService = {
  /**
   * Lists delivery FAQs with optional filters and search.
   */
  async listFaqs(params?: ListFaqsParams): Promise<ListFaqsResponse> {
    const query = new URLSearchParams();
    if (params?.category && params.category !== "ALL") query.append("category", params.category.trim());
    if (params?.published && params.published !== "ALL") query.append("published", params.published.trim());
    if (params?.language && params.language !== "ALL") query.append("language", params.language.trim());
    if (params?.q?.trim()) query.append("q", params.q.trim());
    if (params?.limit !== undefined) query.append("limit", String(params.limit));
    if (params?.offset !== undefined) query.append("offset", String(params.offset));

    const qs = query.toString();
    const endpoint = `/delivery/faqs${qs ? `?${qs}` : ""}`;
    const res = await adminApi.get<ListFaqsResponse>(endpoint);
    return res.data;
  },

  /**
   * Creates a new delivery FAQ entry.
   */
  async createFaq(payload: CreateFaqPayload): Promise<DeliveryFaq> {
    const res = await adminApi.post<{ success: boolean; faq: DeliveryFaq }>(
      "/delivery/faqs",
      payload
    );
    return res.data.faq;
  },

  /**
   * Updates an existing delivery FAQ entry.
   */
  async updateFaq(id: string, payload: UpdateFaqPayload): Promise<DeliveryFaq> {
    const cleanId = id.trim();
    const res = await adminApi.put<{ success: boolean; faq: DeliveryFaq }>(
      `/delivery/faqs/${encodeURIComponent(cleanId)}`,
      payload
    );
    return res.data.faq;
  },

  /**
   * Atomically reorders a batch of FAQs.
   */
  async reorderFaqs(items: ReorderItem[]): Promise<number> {
    const res = await adminApi.post<{ success: boolean; reorderedCount: number }>(
      "/delivery/faqs/reorder",
      { items }
    );
    return res.data.reorderedCount;
  },

  /**
   * Publishes a delivery FAQ.
   */
  async publishFaq(id: string): Promise<boolean> {
    const cleanId = id.trim();
    const res = await adminApi.post<{ success: boolean; isPublished: boolean }>(
      `/delivery/faqs/${encodeURIComponent(cleanId)}/publish`
    );
    return res.data.isPublished;
  },

  /**
   * Unpublishes a delivery FAQ.
   */
  async unpublishFaq(id: string): Promise<boolean> {
    const cleanId = id.trim();
    const res = await adminApi.post<{ success: boolean; isPublished: boolean }>(
      `/delivery/faqs/${encodeURIComponent(cleanId)}/unpublish`
    );
    return res.data.isPublished;
  },

  /**
   * Deletes a delivery FAQ (Superadmin authorization required).
   */
  async deleteFaq(id: string): Promise<boolean> {
    const cleanId = id.trim();
    const res = await adminApi.post<{ success: boolean; deleted: boolean }>(
      `/delivery/faqs/${encodeURIComponent(cleanId)}/delete`
    );
    return res.data.deleted;
  },
};
