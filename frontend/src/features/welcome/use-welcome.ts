"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type Welcome = components["schemas"]["WelcomeOut"];
export type OrganisationIn = components["schemas"]["OrganisationIn"];
export type Invitation = components["schemas"]["InvitationOut"];

/** What the signed-in person can do first. Not in one organisation. */
export function useWelcome() {
  const api = useApi();
  return useQuery({
    queryKey: ["welcome"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/me/welcome");
      if (error) throw apiError(error);
      return data;
    },
  });
}

export function useWelcomeActions() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["welcome"] });
  const accept = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/platform/me/invitations/{invitation_id}/accept", {
        params: { path: { invitation_id: id } },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const register = useMutation({
    mutationFn: async (body: OrganisationIn) => {
      const { data, error } = await api.POST("/api/v1/platform/organizations", { body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  return { accept, register };
}

/** The pending invitations of the current organisation, and invite / revoke. */
export function useTeamInvitations(enabled = true) {
  const api = useApi();
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["invitations"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/invitations");
      if (error) throw apiError(error);
      return data;
    },
  });
  const refresh = () => client.invalidateQueries({ queryKey: ["invitations"] });
  const invite = useMutation({
    mutationFn: async (body: { email: string; roles: string[] }) => {
      const { data, error } = await api.POST("/api/v1/platform/invitations", { body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const resend = useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/platform/invitations/{invitation_id}/send", {
        params: { path: { invitation_id: id } },
      });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const revoke = useMutation({
    mutationFn: async (id: number) => {
      const { error } = await api.DELETE("/api/v1/platform/invitations/{invitation_id}", {
        params: { path: { invitation_id: id } },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { list, invite, resend, revoke };
}

/** The roles of the current organisation (for the invitation form). */
export function useRoles(enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: ["roles"],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/roles");
      if (error) throw apiError(error);
      return data;
    },
  });
}
