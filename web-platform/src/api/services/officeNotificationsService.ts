import type { ApiClient } from "../client";

export type OfficeNoticeTemplate = { id: number; name: string; title: string; body: string };
export type OfficeNoticeReceipt = {
  message_id: number;
  summary: string;
  recipient_id: number;
  sent_at: string;
  read_at: string | null;
};
export type FailedOfficeNotice = {
  id: number;
  channel: string;
  attempts: number;
  last_outcome: string;
};
export type SentOfficeNotice = {
  id: number;
  summary: string;
  request_id: number | null;
  sent_at: string;
  recipient_count: number;
  read_count: number;
};

export function createOfficeNotificationsService(client: ApiClient) {
  const pending = new Map<string, string>();
  async function write<T>(path: string, body: Record<string, unknown>, method = "POST") {
    const signature = JSON.stringify([path, body, method]);
    const key = pending.get(signature) ?? Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
    pending.set(signature, key);
    try {
      const result = await client.request<T>("/office/notifications" + path, {
        method,
        body,
        headers: { "Idempotency-Key": key },
      });
      pending.delete(signature);
      window.dispatchEvent(new Event("office:changed"));
      return result;
    } catch (error) {
      if (error instanceof Error && "status" in error && Number(error.status) < 500) pending.delete(signature);
      throw error;
    }
  }
  return {
    templates: () => client.request<{ items: OfficeNoticeTemplate[] }>("/office/notifications/templates"),
    createTemplate: (body: { name: string; title: string; body: string }) =>
      write<{ id: number; name: string }>("/templates", body),
    updateTemplate: (templateId: number, body: { name: string; title: string; body: string }) =>
      write<{ id: number; name: string }>(`/templates/${templateId}`, body, "PATCH"),
    sendTemplate: (templateId: number, requestId: number, recipientIds: number[]) =>
      write<{ id: number; sent: number }>(`/templates/${templateId}/send`, { request_id: requestId, recipient_ids: recipientIds }),
    receipts: (messageId: number) =>
      client.request<{ items: OfficeNoticeReceipt[] }>(`/office/notifications/messages/${messageId}/receipts`),
    sent: () => client.request<{ items: SentOfficeNotice[] }>("/office/notifications/sent"),
    escalate: (messageId: number) => write<{ id: number; created: number }>(`/messages/${messageId}/escalate`, {}),
    failedJobs: () => client.request<{ items: FailedOfficeNotice[] }>("/office/notifications/retry"),
    retry: (jobIds: number[]) => write<{ retried: number }>("/retry", { job_ids: jobIds }),
  };
}

export type OfficeNotificationsService = ReturnType<typeof createOfficeNotificationsService>;
