import { adminApi } from "./api";

export type IssueStatus = "OPEN" | "IN_PROGRESS" | "RESOLVED" | "CLOSED";
export type IssuePriority = "LOW" | "MEDIUM" | "HIGH" | "URGENT";
export type IssueCategory =
  | "PAYMENT"
  | "GEAR_DAMAGE"
  | "APP_ISSUE"
  | "CUSTOMER_DISPUTE"
  | "ACCIDENT"
  | "OTHER";

export interface AgentIssueListItem {
  id: string;
  partnerId: string;
  partnerName: string;
  deliveryId?: string | null;
  category: IssueCategory | string;
  priority: IssuePriority | string;
  status: IssueStatus | string;
  subject: string;
  description: string;
  assignedAdmin?: string | null;
  createdAt: string;
  updatedAt: string;
  resolvedAt?: string | null;
  messageCount: number;
}

export interface AgentIssueMessage {
  id: string;
  issueId: string;
  authorType: "PARTNER" | "ADMIN";
  authorId: string;
  authorName: string;
  body: string;
  createdAt: string;
}

export interface LinkedDeliverySummary {
  id: string;
  bookingId: string;
  deliveryType: string;
  status: string;
}

export interface AgentIssueDetail extends AgentIssueListItem {
  delivery?: LinkedDeliverySummary | null;
  messages: AgentIssueMessage[];
}

export interface ListAgentIssuesParams {
  status?: string;
  priority?: string;
  category?: string;
  assigned?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ListAgentIssuesResponse {
  success: boolean;
  count: number;
  total: number;
  limit: number;
  offset: number;
  issues: AgentIssueListItem[];
}

export interface GetAgentIssueDetailResponse {
  success: boolean;
  issue: AgentIssueDetail;
}

export interface IssueReplyResponse {
  success: boolean;
  issueId: string;
  messageId: string;
  status: string;
  body: string;
  createdAt: string;
}

export interface IssueStatusResponse {
  success: boolean;
  issueId: string;
  previousStatus: string;
  status: string;
  priority: string;
  resolvedAt?: string | null;
}

export interface IssueAssignResponse {
  success: boolean;
  issueId: string;
  assignedAdmin?: string | null;
}

export const deliveryIssuesService = {
  /**
   * Lists agent issues with optional filtering, search, and pagination.
   */
  async listAgentIssues(params?: ListAgentIssuesParams): Promise<ListAgentIssuesResponse> {
    const query = new URLSearchParams();
    if (params?.status && params.status !== "ALL") query.append("status", params.status.trim());
    if (params?.priority && params.priority !== "ALL") query.append("priority", params.priority.trim());
    if (params?.category && params.category !== "ALL") query.append("category", params.category.trim());
    if (params?.assigned && params.assigned !== "ALL") query.append("assigned", params.assigned.trim());
    if (params?.q?.trim()) query.append("q", params.q.trim());
    if (params?.limit !== undefined) query.append("limit", String(params.limit));
    if (params?.offset !== undefined) query.append("offset", String(params.offset));

    const qs = query.toString();
    const endpoint = `/delivery/issues${qs ? `?${qs}` : ""}`;
    const res = await adminApi.get<ListAgentIssuesResponse>(endpoint);
    return res.data;
  },

  /**
   * Retrieves full details, linked delivery, and message thread for an agent issue.
   */
  async getAgentIssueDetail(issueId: string): Promise<AgentIssueDetail> {
    const cleanId = issueId.trim();
    const res = await adminApi.get<GetAgentIssueDetailResponse>(
      `/delivery/issues/${encodeURIComponent(cleanId)}`
    );
    return res.data.issue;
  },

  /**
   * Submits an administrative plain-text reply to an agent issue.
   */
  async replyToIssue(issueId: string, body: string): Promise<IssueReplyResponse> {
    const cleanId = issueId.trim();
    const res = await adminApi.post<IssueReplyResponse>(
      `/delivery/issues/${encodeURIComponent(cleanId)}/reply`,
      { body: body.trim() }
    );
    return res.data;
  },

  /**
   * Updates status and optional priority of an issue.
   */
  async updateIssueStatus(
    issueId: string,
    status: IssueStatus | string,
    reason?: string,
    priority?: IssuePriority | string
  ): Promise<IssueStatusResponse> {
    const cleanId = issueId.trim();
    const res = await adminApi.post<IssueStatusResponse>(
      `/delivery/issues/${encodeURIComponent(cleanId)}/status`,
      {
        status: status.trim().toUpperCase(),
        reason: reason?.trim() || undefined,
        priority: priority ? priority.trim().toUpperCase() : undefined,
      }
    );
    return res.data;
  },

  /**
   * Assigns an issue to an admin or clears assignment.
   */
  async assignIssue(
    issueId: string,
    assignedAdmin?: string | null,
    notes?: string
  ): Promise<IssueAssignResponse> {
    const cleanId = issueId.trim();
    const res = await adminApi.post<IssueAssignResponse>(
      `/delivery/issues/${encodeURIComponent(cleanId)}/assign`,
      {
        assignedAdmin: assignedAdmin ? assignedAdmin.trim() : null,
        notes: notes?.trim() || undefined,
      }
    );
    return res.data;
  },
};
