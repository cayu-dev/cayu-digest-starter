import * as React from "react";
import { queryOptions, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { queryContentProps, type Requester, watchInterval } from "@kit/data";
import { News01Icon } from "@kit/icons";
import { AppPageHeader, AppPageSection, AppPageTitle } from "@kit/layouts/app";
import { formatDateTime, formatRelative } from "@kit/lib";
import { AsyncContent } from "@kit/patterns";
import { Alert, AlertDescription, AlertTitle, Badge, Button, Card, CardContent, Skeleton } from "@kit/ui";
import type { AppArea } from "../app/area";
import { useAreaApi } from "../app/services";

/** The page's own words. "Shipped" fits a product team; another team finishes or solves things. */
const DONE = "Shipped";
const NOTHING_DONE = "Nothing shipped since the last digest";
const NOBODY = "Nobody has it";

const item = z.object({
  ref: z.string(),
  url: z.url({ protocol: /^https$/ }),
  title: z.string().nullable(),
  group: z.string().nullable(),
  who: z.array(z.string()),
});
const digest = z.object({
  at: z.string(),
  since: z.string(),
  sample: z.boolean(),
  preview: z.boolean().optional(),
  changed: z.boolean(),
  brief: z.object({ text: z.string().nullable(), problem: z.string().nullable() }),
  people: z.array(z.object({ name: z.string().nullable(), refs: z.array(z.string()) })),
  stuck: z.array(item.extend({ why: z.string(), waited: z.string() })),
  done: z.array(item.extend({ done_at: z.string() })),
  numbers: z.array(z.object({ name: z.string(), count: z.number(), usual: z.number().nullable(), unusual: z.boolean() })),
  gaps: z.array(z.object({ source: z.string(), what: z.string(), reason: z.string() })),
});
const digests = z.array(z.object({ name: z.string(), last: digest.nullable() }));
type Item = z.infer<typeof item>;
type Digest = z.infer<typeof digest>;

function digestApi(request: Requester) {
  return { last: (signal?: AbortSignal) => request("digests", { signal, schema: digests }) };
}

/** THE AGENT'S OWN. The last digest, from `GET /app/digests`: the app's home page. */
export const digestArea: AppArea = {
  id: "digest",
  label: "Digest",
  icon: News01Icon,
  path: "/",
  routes: () => [{ index: true, Component: DigestPage }],
};

function DigestPage() {
  const api = useAreaApi(digestApi);
  const [chosen, choose] = React.useState<string>();
  const all = useQuery(
    queryOptions({
      queryKey: ["digests"],
      queryFn: ({ signal }) => api.last(signal),
      refetchInterval: watchInterval<z.infer<typeof digests>>(),
    }),
  );
  const { state, ...content } = queryContentProps(all, "Couldn't load the digest.");
  const shown = all.data?.find((one) => one.name === chosen) ?? all.data?.[0];
  const last = shown?.last;
  return (
    <div className="flex flex-col gap-page-section" data-origin="own">
      <AppPageHeader description={last ? `Written ${formatDateTime(last.at)}. Covers what happened since ${formatDateTime(last.since)}.` : undefined}>
        <AppPageTitle>Digest</AppPageTitle>
      </AppPageHeader>
      {all.data && all.data.length > 1 ? (
        <div className="flex flex-wrap gap-2">
          {all.data.map(({ name }) => (
            <Button key={name} size="sm" variant={name === shown?.name ? "secondary" : "ghost"} aria-pressed={name === shown?.name} onClick={() => choose(name)}>
              {name}
            </Button>
          ))}
        </div>
      ) : null}
      <AsyncContent
        {...content}
        state={state === "ready" && !last ? "empty" : state}
        emptyTitle="No digest to show"
        emptyDescription="The first one is written as soon as the digest worker runs. If the agent's code was changed since the last one, ask for one more. The README says how to do both."
        skeleton={<Skeleton className="h-64 w-full" />}
      >
        {last ? <DigestContent digest={last} /> : null}
      </AsyncContent>
    </div>
  );
}

function DigestContent({ digest: { sample, preview, changed, brief, people, stuck, done, numbers, gaps } }: { digest: Digest }) {
  // An empty list means "nothing" only when everything could be read.
  const none = (text: string) => <p className="text-sm text-muted-foreground">{gaps.length ? "Nothing in what could be read" : text}</p>;
  const work = new Map(stuck.map((one) => [one.ref, one]));
  return (
    <div className="flex flex-col gap-page-section">
      {sample ? (
        <Alert variant="info">
          <AlertTitle>This is an example with a made-up company</AlertTitle>
          <AlertDescription>
            This agent reads where a team works and tells it who needs to act, what is stuck and what was finished. To make it yours, give your coding agent the
            prompt at the top of the README.
          </AlertDescription>
        </Alert>
      ) : preview ? (
        <p className="text-sm text-muted-foreground">This is a preview. The next digest on the schedule covers all of it again.</p>
      ) : null}
      {changed && !brief.text ? null : (
        <Card>
          <CardContent className="flex flex-col gap-2">
            {changed ? null : <p className="font-medium">{gaps.length ? "Nothing changed in what could be read." : "Nothing changed since the last digest."}</p>}
            {brief.text ? <p className="max-w-3xl whitespace-pre-line wrap-anywhere">{brief.text}</p> : null}
          </CardContent>
        </Card>
      )}
      <AppPageSection title="Who needs to act">
        {people.length ? (
          <ul className="flex flex-col divide-y text-sm">
            {people.map(({ name, refs }) => (
              <li key={name ?? ""} className="flex flex-col gap-2 py-4 first:pt-0 last:pb-0 sm:flex-row sm:gap-4">
                <span className="shrink-0 font-medium wrap-anywhere sm:w-40">{name ?? NOBODY}</span>
                <ul className="flex min-w-0 flex-col gap-3">
                  {refs.map((ref) => {
                    const one = work.get(ref);
                    return one ? <Work key={ref} item={one} note={one.why} waited={one.waited} /> : null;
                  })}
                </ul>
              </li>
            ))}
          </ul>
        ) : (
          none("Nothing is stuck")
        )}
      </AppPageSection>
      {gaps.length ? (
        <Alert variant="warning">
          <AlertTitle>Something couldn&apos;t be read, so this digest may be missing something</AlertTitle>
          <AlertDescription>
            <ul className="flex flex-col gap-1">
              {gaps.map((gap) => (
                <li key={`${gap.source} ${gap.what}`} className="wrap-anywhere">
                  {gap.source}: {gap.what}. {gap.reason}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}
      {brief.problem ? <p className="text-sm text-muted-foreground wrap-anywhere">{brief.problem}</p> : null}
      <AppPageSection title={DONE}>
        {done.length ? (
          <ul className="flex flex-col gap-3 text-sm">
            {done.map((one) => (
              <Work key={one.ref} item={one} note={[...one.who, formatRelative(one.done_at)].join(", ")} />
            ))}
          </ul>
        ) : (
          none(NOTHING_DONE)
        )}
      </AppPageSection>
      {numbers.length ? (
        <AppPageSection title="Numbers">
          <ul className="flex flex-col gap-2 text-sm">
            {numbers.map(({ name, count, usual, unusual }) => (
              <li key={name} className="flex flex-wrap items-center gap-x-2 wrap-anywhere">
                <span>
                  {name}: <span className="font-medium">{count}</span>
                  {usual === null ? null : <span className="text-muted-foreground"> (usually {usual})</span>}
                </span>
                {unusual ? (
                  <Badge variant="secondary">Unusual</Badge>
                ) : null}
              </li>
            ))}
          </ul>
        </AppPageSection>
      ) : null}
    </div>
  );
}

function Work({ item: { ref, url, title, group }, note, waited }: { item: Item; note: string; waited?: string }) {
  const more = [title ? ref : null, group, waited ? `waiting ${waited}` : null].filter(Boolean);
  return (
    <li className="flex min-w-0 flex-col wrap-anywhere">
      <span>
        <a href={url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
          {title ?? ref}
        </a>
        <span className="text-muted-foreground"> · {note}</span>
      </span>
      {more.length ? <span className="text-muted-foreground">{more.join(" · ")}</span> : null}
    </li>
  );
}
