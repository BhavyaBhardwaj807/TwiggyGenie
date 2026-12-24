export type Address = { city: string; line: string; lat: number; lng: number };
export type Profile = {
  id: string;
  email: string;
  name: string | null;
  diet: string;
  allergens: string[];
  budget: number;
  address: Address;
};
export type Line = {
  dish_id: string;
  name: string;
  price: number;
  quantity: number;
};
export type Cart = {
  saved_bags?: { name: string; items: Line[] }[];
  restaurant_id: string | null;
  items: Line[];
  total: number;
  eta: number | null;
  constraints: { budget: number; diets: string[]; allergens: string[] };
  version: number;
  address: Address;
};
export type Dish = {
  id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  rating: number;
  eta: number;
};
export type Restaurant = {
  id: string;
  name: string;
  city: string;
  cuisine: string;
};
export type Catalogue = {
  cities: Record<string, [number, number]>;
  ingredients: string[];
  restaurants: Restaurant[];
  dishes: { id: string; name: string; restaurant_id: string }[];
};
export type Recommendation = {
  dish: Dish;
  restaurant: Restaurant & { is_open: boolean };
  reasons: string[];
};
export type Pref = {
  id: string;
  source: "explicit" | "inferred";
  kind: string;
  value: string | number | string[] | number[];
};
export type Preview = {
  expires: number;
  additional_required: boolean;
  summary: Cart;
};
export type Tool = { name: string; success?: boolean; duration?: number };
export type Selection = {
  source: string;
  dish_id: string;
  restaurant_id: string;
  version: number;
  action: "add" | "switch" | "separate" | "keep";
};
export type Turn = {
  conflict?: Selection;
  id: string;
  original: string;
  reply: string;
  recommendations: Recommendation[];
  metrics: { tools: Tool[] };
  order_id?: string;
  error?: string;
};
export type Thread = {
  reset_since?: number;
  active?: { diet?: string | null };
  group?: unknown;
  conversation_id: string;
  messages: Turn[];
  pending: Preview | null;
  stage: string;
};
export type Order = {
  id: string;
  restaurant_id: string;
  status: string;
  created: number;
  items: Line[];
  total: number;
  timeline: { status: string; at: number }[];
  estimated_delivery: number | null;
  can_cancel: boolean;
};
export type Summary = {
  conversation_id: string;
  updated: number;
  title: string | null;
};
