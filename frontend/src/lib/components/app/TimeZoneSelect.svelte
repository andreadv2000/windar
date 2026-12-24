<script lang="ts">
import { localTimeZone, zoneLabel } from "../../eventDraft";
import { t } from "../../i18n";
import Select from "./Select.svelte";

/** A time zone, or none (""). */
interface Props {
  label: string;
  value: string;
  onpick: (zone: string) => void;
}

let { label, value, onpick }: Props = $props();

const zones = (Intl.supportedValuesOf?.("timeZone") ?? [localTimeZone()])
  .map((zone) => ({ value: zone, label: zoneLabel(zone) }))
  .sort((a, b) => a.label.localeCompare(b.label));
const options = $derived([{ value: "", label: t("None") }, ...zones]);
</script>

<Select {label} {value} {options} {onpick} />
