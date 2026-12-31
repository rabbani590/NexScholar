"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

const topics = {
  general: "General question",
  account: "Account or billing",
  university: "University agreement",
  privacy: "Privacy or data request",
} as const;
type Topic = keyof typeof topics;

/** There is no message inbox on the server, so this opens the visitor's own email app with the message filled in. */
export function ContactForm({ email, initialTopic }: { email: string; initialTopic: Topic }) {
  const [topic, setTopic] = React.useState<Topic>(initialTopic);

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const body = `${data.get("message")}\n\n${data.get("name")}`;
    window.location.href = `mailto:${email}?subject=${encodeURIComponent(`NexScholar: ${topics[topic]}`)}&body=${encodeURIComponent(body)}`;
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <Field label="Your name">
        <Input name="name" autoComplete="name" required />
      </Field>
      <Select value={topic} onValueChange={(v) => setTopic(v as Topic)}>
        <Field label="Topic">
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
        </Field>
        <SelectContent>
          {Object.entries(topics).map(([k, v]) => (
            <SelectItem key={k} value={k}>
              {v}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Field label="Message">
        <Textarea name="message" required className="min-h-36" />
      </Field>
      <div>
        <Button type="submit" size="lg">
          Write in your email app
        </Button>
        <p className="mt-3 text-sm text-muted-foreground">
          This opens your email app with the message ready to send. You can also write to{" "}
          <a className="text-link underline underline-offset-4" href={`mailto:${email}`}>
            {email}
          </a>
          .
        </p>
      </div>
    </form>
  );
}
