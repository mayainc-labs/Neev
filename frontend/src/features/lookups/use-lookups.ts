"use client";

import { useQuery } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type Location = S["LocationOut"];
export type GstRegistration = S["GstRegistrationOut"];
export type Vehicle = S["VehicleOut"];
export type Driver = S["DriverOut"];

/** Master data for the pickers. The lists are small, so each hook loads the whole active list. */

export function useActiveVariants() {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "variants"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/variants", {
        params: { query: { active: true } },
      });
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}

/** Item names by id, with inactive items too, so an old document still shows its item names. */
export function useVariantNames() {
  const api = useApi();
  const query = useQuery({
    queryKey: ["lookups", "variants-all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/variants");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
  const names = new Map((query.data ?? []).map((v) => [v.id, v.name]));
  const kinds = new Map((query.data ?? []).map((v) => [v.id, v.kind]));
  return { names, kinds, query };
}

/** Location names by id (all locations, active or not). */
export function useLocationNames() {
  const api = useApi();
  const query = useQuery({
    queryKey: ["lookups", "locations-all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/locations");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
  return { names: new Map((query.data ?? []).map((l) => [l.id, l.name])), query };
}

export function useLocationList(kind?: "yard" | "in_transit") {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "locations", kind ?? "all"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/locations", {
        params: { query: { kind, active: true } },
      });
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}

/** The yards the signed-in user works at. `all_locations` users see every yard. */
export function useMyLocations() {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "my-locations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/inventory/my-locations");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}

export function useGstRegistrations() {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "gst-registrations"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/platform/gst-registrations");
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}

export function useVehicles() {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "vehicles"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/parties/vehicles", {
        params: { query: { active: true } },
      });
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}

export function useDrivers() {
  const api = useApi();
  return useQuery({
    queryKey: ["lookups", "drivers"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/parties/drivers", {
        params: { query: { active: true } },
      });
      if (error) throw apiError(error);
      return data;
    },
    staleTime: 60_000,
  });
}
