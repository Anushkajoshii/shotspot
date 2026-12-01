import { appleDirections, googleDirections } from "@/lib/directions";

/** "Directions: Google Maps · Apple Maps", for a spot with coordinates. */
export function Directions({
  lat,
  lon,
  name,
  text,
}: {
  lat: number;
  lon: number;
  name: string;
  text: { directions: string; google: string; apple: string };
}) {
  const link = "rounded-lg border border-line px-3 py-2 font-medium hover:border-accent hover:text-accent";
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">{text.directions}:</span>
      <a href={googleDirections(lat, lon)} target="_blank" rel="noopener noreferrer" className={link}>
        {text.google} ↗
      </a>
      <a href={appleDirections(lat, lon, name)} target="_blank" rel="noopener noreferrer" className={link}>
        {text.apple} ↗
      </a>
    </div>
  );
}
