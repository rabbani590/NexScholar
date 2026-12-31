/**
 * The types of the API, found by the address that a screen writes: "/graphs/{graph_id}" fits `/graphs/${id}?limit=10`.
 * They come from the server's own schema (npm run types), so a field that is renamed there stops the build here.
 */
import type { components, paths } from "./schema";

export type Method = "get" | "post" | "put" | "patch" | "delete";
/** A named shape of the API: Shape<"GraphDetail">. */
export type Shape<K extends keyof components["schemas"]> = components["schemas"][K];

type Address = keyof paths extends infer K ? (K extends `/api/v1${infer P}` ? P : never) : never;
type Has<M extends Method> = {
  [A in Address]: paths[`/api/v1${A}` & keyof paths] extends Record<M, { responses: unknown }> ? A : never;
}[Address];
type Tables = { [M in Method]: Has<M> };

type Bare<P extends string> = P extends `${infer A}?${string}` ? A : P;
type SameSegment<P extends string, K extends string> = K extends `{${string}}`
  ? true
  : string extends P
    ? false
    : P extends K
      ? true
      : false;
type Fits<P extends string, K extends string> = P extends `${infer A}/${infer Rest}`
  ? K extends `${infer B}/${infer Others}`
    ? SameSegment<A, B> extends true
      ? Fits<Rest, Others>
      : false
    : false
  : K extends `${string}/${string}`
    ? false
    : SameSegment<P, K>;
type Find<P extends string, All extends string> = All extends string
  ? Fits<P, All> extends true
    ? All
    : never
  : never;
type RouteOf<P extends string, M extends Method> = P extends Tables[M] ? P : Find<P, Tables[M]>;
type Way<P, M extends Method> = P extends string
  ? paths[`/api/v1${RouteOf<Bare<P>, M>}` & keyof paths] extends infer W
    ? W extends Record<M, infer O>
      ? O
      : never
    : never
  : never;

type Json<R> = R extends { content: { "application/json": infer T } } ? T : undefined;
/** What the API answers at this address. */
export type AnswerOf<P, M extends Method = "get"> =
  Way<P, M> extends { responses: infer R } ? { [S in keyof R]: Json<R[S]> }[keyof R] : never;
/** What this address takes as its body. */
export type BodyOf<P, M extends Method> =
  Way<P, M> extends { requestBody?: infer B }
    ? NonNullable<B> extends { content: infer C }
      ? C extends { "application/json": infer T }
        ? T
        : FormData
      : undefined
    : undefined;
/** Put beside the address: an unknown one is refused by the compiler. */
export type Known<P, M extends Method> = [Way<P, M>] extends [never] ? { "no such address in the API": M } : unknown;
