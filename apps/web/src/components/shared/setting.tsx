import type { ReactNode } from "react";

/** A titled block in the settings. */
export function SettingGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mb-9">
      <h3 className="border-b pb-2.5 text-[0.9375rem] font-medium">{title}</h3>
      <div className="mt-4 flex flex-col gap-5">{children}</div>
    </section>
  );
}

interface SettingRowProps {
  label: string;
  description?: ReactNode;
  /** Connects the label to the control, when the control has an ID. */
  htmlFor?: string;
  /** The control on the right. */
  children?: ReactNode;
}

export function SettingRow({ label, description, htmlFor, children }: SettingRowProps) {
  const Label = htmlFor ? "label" : "div";

  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
      <div className="min-w-48 flex-1">
        <Label {...(htmlFor && { htmlFor })} className="text-sm">
          {label}
        </Label>
        {description && (
          <p className="mt-0.5 text-[0.8125rem] text-pretty wrap-break-word text-muted-foreground">
            {description}
          </p>
        )}
      </div>
      {children}
    </div>
  );
}
