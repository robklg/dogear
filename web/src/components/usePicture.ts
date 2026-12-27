import { useLayoutEffect, useState } from "preact/hooks";

/** The address of a photo that the browser holds, for as long as a picture of it shows. */
export function usePicture(image: Blob | null): string {
  const [url, setUrl] = useState("");
  useLayoutEffect(() => {
    if (image === null) {
      setUrl("");
      return undefined;
    }
    const address = URL.createObjectURL(image);
    setUrl(address);
    return () => {
      URL.revokeObjectURL(address);
    };
  }, [image]);
  return url;
}
