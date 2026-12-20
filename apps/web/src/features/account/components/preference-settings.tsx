"use client";

import { useTheme } from "next-themes";

import { SettingGroup, SettingRow } from "@/components/shared/setting";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useCurrentUser } from "@/features/auth";
import { toastError } from "@/lib/toast-error";

import { useUpdateProfile } from "../hooks/use-update-profile";

const THEMES = [
  { value: "system", label: "Use system setting" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

// The app is in English. This only chooses how dates and numbers are written.
const FORMATS = [
  "en-US",
  "en-GB",
  "en-IN",
  "de-DE",
  "es-ES",
  "fr-FR",
  "hi-IN",
  "it-IT",
  "ja-JP",
  "ko-KR",
  "nl-NL",
  "pl-PL",
  "pt-BR",
  "sv-SE",
  "zh-CN",
];

// A select cannot hold null, which means "whatever the browser uses".
const BROWSER = "browser";

const orNull = (value: string) => (value === BROWSER ? null : value);

export function PreferenceSettings() {
  const { theme = "system", setTheme } = useTheme();
  const user = useCurrentUser();
  const update = useUpdateProfile();
  const languages = new Intl.DisplayNames("en", { type: "language" });
  const browserTimezone = new Intl.DateTimeFormat().resolvedOptions().timeZone;

  return (
    <>
      <SettingGroup title="Appearance">
        <SettingRow label="Theme" htmlFor="theme" description="Applies to this device.">
          <Select value={theme} onValueChange={setTheme}>
            <SelectTrigger id="theme" className="w-52">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {THEMES.map(({ value, label }) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </SettingRow>
      </SettingGroup>
      <SettingGroup title="Dates and times">
        <SettingRow label="Format" htmlFor="format" description="How dates and numbers look.">
          <Select
            value={user.locale ?? BROWSER}
            onValueChange={(value) =>
              update.mutate({ body: { locale: orNull(value) } }, { onError: toastError })
            }
          >
            <SelectTrigger id="format" className="w-52">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={BROWSER}>Use browser setting</SelectItem>
              {FORMATS.map((locale) => (
                <SelectItem key={locale} value={locale}>
                  {languages.of(locale)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </SettingRow>
        <SettingRow
          label="Time zone"
          htmlFor="timezone"
          description={`This device uses ${browserTimezone.replaceAll("_", " ")}.`}
        >
          <Select
            value={user.timezone ?? BROWSER}
            onValueChange={(value) =>
              update.mutate({ body: { timezone: orNull(value) } }, { onError: toastError })
            }
          >
            <SelectTrigger id="timezone" className="w-52">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={BROWSER}>Use device time zone</SelectItem>
              {Intl.supportedValuesOf("timeZone").map((timezone) => (
                <SelectItem key={timezone} value={timezone}>
                  {timezone.replaceAll("_", " ")}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </SettingRow>
      </SettingGroup>
    </>
  );
}
