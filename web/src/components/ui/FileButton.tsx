import type { JSX } from "preact";

interface FileButtonProps {
  /** What the button says. */
  readonly label: string;
  /** Whether several photos can be chosen at once. */
  readonly multiple: boolean;
  /** The id of the element that describes the button. */
  readonly describedBy?: string | undefined;
  /** What to do with the chosen photos, in the order in which the device gives them. */
  readonly choose: (files: readonly File[]) => void;
}

/**
 * A quiet button that chooses photos of the device. The transparent input lies
 * over the whole of it, so that a tap reaches the input itself, and takes no
 * photo by itself: the device offers its photos and its camera app.
 */
export function FileButton({ label, multiple, describedBy, choose }: FileButtonProps): JSX.Element {
  return (
    <label class="quiet file-button">
      {label}
      <input
        type="file"
        accept="image/*"
        multiple={multiple}
        aria-describedby={describedBy}
        onChange={(event) => {
          const files = Array.from(event.currentTarget.files ?? []);
          // So that the same photo can be chosen again.
          event.currentTarget.value = "";
          if (files.length > 0) {
            choose(files);
          }
        }}
      />
    </label>
  );
}
