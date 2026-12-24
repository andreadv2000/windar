import { t } from "./i18n";

/** The themes to choose from, with a sun, a screen and a moon. */
export const themeOptions = () => [
  {
    value: "light" as const,
    label: t("Light"),
    icon: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4",
  },
  {
    value: "system" as const,
    label: t("System"),
    icon: "M4 4.5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-10a1 1 0 0 1 1-1zM9 20.5h6M12 16.5v4",
  },
  { value: "dark" as const, label: t("Dark"), icon: "M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z" },
];
