<script lang="ts">
/** An on/off switch. */
interface Props {
  checked: boolean;
  label: string;
  disabled?: boolean;
  /** Called after the user flips it. */
  onchange?: (checked: boolean) => void;
}

let { checked = $bindable(), label, disabled = false, onchange }: Props = $props();

function flip(): void {
  checked = !checked;
  onchange?.(checked);
}
</script>

<button type="button" class="switch" role="switch" aria-checked={checked} aria-label={label} {disabled} onclick={flip}>
  <span class="knob"></span>
</button>

<style>
  .switch {
    position: relative;
    width: 44px;
    height: 26px;
    flex-shrink: 0;
    border-radius: 13px;
    background: var(--off);
    transition: background 150ms;
  }
  .switch:disabled {
    opacity: 0.4;
  }
  .switch[aria-checked="true"] {
    background: #34c759;
  }
  .knob {
    position: absolute;
    top: 2px;
    left: 2px;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: white;
    box-shadow: 0 1px 3px light-dark(rgb(0 0 0 / 0.14), rgb(0 0 0 / 0.3));
    transition: transform 150ms;
  }
  .switch[aria-checked="true"] .knob {
    transform: translateX(18px);
  }
</style>
