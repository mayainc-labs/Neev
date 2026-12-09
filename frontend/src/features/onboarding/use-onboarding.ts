"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type Onboarding = components["schemas"]["OnboardingOut"];
export type GuideKey = "checklist.hidden" | "tour.receipt" | "tour.trip" | "tour.approvals" | "tour.transfer";

/** The "Getting started" checklist. FastAPI decides which steps are done. */
export function useOnboarding() {
  const api = useApi();
  return useQuery({
    queryKey: ["onboarding"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/onboarding");
      if (error) throw apiError(error);
      return data;
    },
  });
}

/** The guides (tours, the hidden checklist) that this user has seen. */
export function useGuides() {
  const api = useApi();
  return useQuery({
    queryKey: ["guides"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/me/guides");
      if (error) throw apiError(error);
      return new Set(data);
    },
    staleTime: 5 * 60_000,
  });
}

export function useGuideMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["guides"] }),
      client.invalidateQueries({ queryKey: ["onboarding"] }),
    ]);
  const markSeen = useMutation({
    mutationFn: async (key: GuideKey) => {
      const { error } = await api.POST("/api/v1/platform/me/guides/{guide_key}", {
        params: { path: { guide_key: key } },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const forget = useMutation({
    mutationFn: async (key: GuideKey) => {
      const { error } = await api.DELETE("/api/v1/platform/me/guides/{guide_key}", {
        params: { path: { guide_key: key } },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { markSeen, forget };
}
