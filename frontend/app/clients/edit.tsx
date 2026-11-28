import { useQuery } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";

import { api, ApiError, mutate } from "@/src/api";
import { useFeedback } from "@/src/feedback";
import { ClientFields, emptyClient } from "@/src/components/client-fields";
import { useSettings } from "@/src/hooks";
import { Button, Loading, Screen } from "@/src/ui";

export default function ClientEdit() {
  const { id } = useLocalSearchParams<{ id?: string }>();
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  const { data: settings } = useSettings();
  const existing = useQuery<any>({ queryKey: ["client", id], queryFn: () => api(`/clients/${id}`), enabled: !!id });
  const [v, setV] = useState(emptyClient);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    const c = existing.data?.client;
    if (c) setV(Object.fromEntries(Object.keys(emptyClient).map((k) => [k, c[k] ?? ""])) as any);
  }, [existing.data]);
  const set = (k: keyof typeof emptyClient, val: string) => setV((p) => ({ ...p, [k]: val }));

  const save = async (force = false) => {
    setSaving(true);
    try {
      const out = await mutate(id ? `/clients/${id}` : "/clients", id ? "PUT" : "POST", { ...v, force_new: force });
      toast(id ? "Client updated" : "Client saved");
      router.replace(`/clients/${out.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "duplicate_client") {
        const m = e.data.matches[0];
        const create = await confirm({ title: "Possible duplicate", message: `${e.message}\n\nExisting: ${m.name} (${m.phone})`, confirmText: id ? "Save anyway" : "Create new anyway", cancelText: "Open existing" });
        if (create) return save(true);
        router.replace(`/clients/${m.id}`);
      } else toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  };
  if (id && existing.isLoading) return <Screen title="Edit client"><Loading /></Screen>;
  return (
    <Screen title={id ? "Edit client" : "New client"} testID="client-edit-screen" footer={<Button style={{ flex: 1 }} title="Save client" loading={saving} onPress={() => save()} testID="client-save-button" />}>
      <ClientFields v={v} set={set} settings={settings} />
    </Screen>
  );
}
