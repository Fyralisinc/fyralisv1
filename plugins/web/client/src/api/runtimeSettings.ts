import { request } from "./client";

export type SettingSchema = {
  title?: string;
  description?: string;
  type?: string;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  properties?: Record<string, SettingSchema>;
  $ref?: string;
  $defs?: Record<string, SettingSchema>;
};
export type RuntimeSettingsDocument = {
  revision: number;
  active_revision: number;
  restart_required: boolean;
  settings: Record<string, unknown>;
  active_settings: Record<string, unknown>;
  schema: SettingSchema;
  semantic_fields: Record<string, SettingSchema>;
  automation_status: { status: string };
};
export const runtimeSettingsApi = {
  read: () => request<RuntimeSettingsDocument>("/runtime-settings"),
  update: (
    expected_revision: number,
    changes: Record<string, number | boolean>,
  ) =>
    request<RuntimeSettingsDocument>("/runtime-settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ expected_revision, changes }),
    }),
};
