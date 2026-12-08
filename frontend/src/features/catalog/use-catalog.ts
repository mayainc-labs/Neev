"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiError, useApi } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

type S = components["schemas"];
export type Variant = S["VariantOut"];
export type Product = S["ProductOut"];
export type ProductKind = Product["kind"];
export type VariantIn = S["VariantIn"];
export type ProductIn = S["ProductIn"];

export const KIND_LABEL: Record<ProductKind, string> = { brick: "Brick", aac: "AAC block", bjm: "BJM" };

/** All catalog lists in one hook. The lists are small (tens of rows), so the screen filters them. */
export function useCatalog() {
  const api = useApi();
  const variants = useQuery({
    queryKey: ["catalog", "variants"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/variants");
      if (error) throw apiError(error);
      return data;
    },
  });
  const products = useQuery({
    queryKey: ["catalog", "products"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/products");
      if (error) throw apiError(error);
      return data;
    },
  });
  const units = useQuery({
    queryKey: ["catalog", "units"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/units");
      if (error) throw apiError(error);
      return data;
    },
  });
  const marks = useQuery({
    queryKey: ["catalog", "marks"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/brick-marks");
      if (error) throw apiError(error);
      return data;
    },
  });
  const qualities = useQuery({
    queryKey: ["catalog", "qualities"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/brick-qualities");
      if (error) throw apiError(error);
      return data;
    },
  });
  const brands = useQuery({
    queryKey: ["catalog", "brands"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/v1/catalog/brands");
      if (error) throw apiError(error);
      return data;
    },
  });
  return { variants, products, units, marks, qualities, brands };
}

export function useCatalogMutations() {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["catalog"] });
  const createVariant = useMutation({
    mutationFn: async (body: VariantIn) => {
      const { data, error } = await api.POST("/api/v1/catalog/variants", { body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const setVariantActive = useMutation({
    mutationFn: async ({ id, active }: { id: number; active: boolean }) => {
      const { error } = await api.PATCH("/api/v1/catalog/variants/{variant_id}", {
        params: { path: { variant_id: id } },
        body: { active },
      });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const createProduct = useMutation({
    mutationFn: async (body: ProductIn) => {
      const { data, error } = await api.POST("/api/v1/catalog/products", { body });
      if (error) throw apiError(error);
      return data;
    },
    onSuccess: refresh,
  });
  const createMark = useMutation({
    mutationFn: async (name: string) => {
      const { error } = await api.POST("/api/v1/catalog/brick-marks", { body: { name } });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  const createBrand = useMutation({
    mutationFn: async (name: string) => {
      const { error } = await api.POST("/api/v1/catalog/brands", { body: { name } });
      if (error) throw apiError(error);
    },
    onSuccess: refresh,
  });
  return { createVariant, setVariantActive, createProduct, createMark, createBrand };
}
