interface Bat {
  id: number;
  latinName: string;
  commonName: string;
  family: string;
  imageUrl: string;
  imageAttribution: string;
}

type RevealType = "family" | "common" | "latin";
type Region = "brazil" | "uk";

const DATA_FILES: Record<Region, string> = {
  brazil: "data/bats_brazil.json",
  uk: "data/bats_uk.json",
};

// --- Dark mode ---
const btn = document.querySelector<HTMLButtonElement>("[data-toggle='dark']");

function applyDarkMode(isDark: boolean): void {
  document.body.classList.toggle("dark-theme", isDark);
  if (btn) btn.textContent = isDark ? "Light-Mode" : "Dark-Mode";
}

applyDarkMode(localStorage.getItem("darkMode") === "true");

if (btn) {
  btn.addEventListener("click", () => {
    const isDark = document.body.classList.toggle("dark-theme");
    localStorage.setItem("darkMode", String(isDark));
    btn.textContent = isDark ? "Light-Mode" : "Dark-Mode";
  });
}

// --- State ---
let allBats: Bat[] = [];
let bats: Bat[] = [];
let currentIndex = 0;
let currentRegion: Region = (localStorage.getItem("region") as Region) || "brazil";
let hideNoImage = localStorage.getItem("hideNoImage") !== "false"; // default ON

// --- Region toggle ---
const btnBrazil = document.getElementById("btn-region-brazil") as HTMLButtonElement;
const btnUK = document.getElementById("btn-region-uk") as HTMLButtonElement;

function updateRegionButtons(): void {
  btnBrazil.classList.toggle("btn-toggle--active", currentRegion === "brazil");
  btnUK.classList.toggle("btn-toggle--active", currentRegion === "uk");
}

btnBrazil.addEventListener("click", () => switchRegion("brazil"));
btnUK.addEventListener("click", () => switchRegion("uk"));

function switchRegion(region: Region): void {
  if (region === currentRegion) return;
  currentRegion = region;
  localStorage.setItem("region", region);
  updateRegionButtons();
  loadBats();
}

// --- Hide no-image toggle ---
const toggleImages = document.getElementById("toggle-images") as HTMLInputElement;
toggleImages.checked = hideNoImage;

toggleImages.addEventListener("change", () => {
  hideNoImage = toggleImages.checked;
  localStorage.setItem("hideNoImage", String(hideNoImage));
  applyFilter();
});

function applyFilter(): void {
  bats = hideNoImage ? allBats.filter((b) => b.imageUrl) : [...allBats];
  shuffle(bats);
  currentIndex = 0;
  showBat();
}

// --- Quiz logic ---
async function loadBats(): Promise<void> {
  try {
    const response = await fetch(DATA_FILES[currentRegion]);
    allBats = await response.json();
    applyFilter();
  } catch (e) {
    console.error("Failed to load bat data:", e);
  }
}

function shuffle(array: Bat[]): void {
  for (let i = array.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [array[i], array[j]] = [array[j], array[i]];
  }
}

function showBat(): void {
  const bat = bats[currentIndex];
  if (!bat) return;

  const img = document.getElementById("bat-image") as HTMLImageElement;
  const placeholder = document.getElementById("bat-placeholder")!;
  const attribution = document.getElementById("bat-attribution")!;

  // Reset reveals
  const types: RevealType[] = ["family", "common", "latin"];
  types.forEach((type) => {
    const answer = document.getElementById(`answer-${type}`)!;
    const button = document.getElementById(`btn-${type}`) as HTMLButtonElement;
    answer.classList.remove("visible");
    answer.textContent = "";
    button.disabled = false;
  });

  // Set answers (hidden)
  document.getElementById("answer-family")!.textContent = bat.family;
  document.getElementById("answer-common")!.textContent = bat.commonName;
  document.getElementById("answer-latin")!.textContent = bat.latinName;

  // Load image
  if (bat.imageUrl) {
    img.classList.add("hidden");
    placeholder.classList.remove("hidden");
    placeholder.querySelector("span")!.textContent = "loading...";

    img.onload = () => {
      img.classList.remove("hidden");
      placeholder.classList.add("hidden");
    };
    img.onerror = () => {
      placeholder.querySelector("span")!.textContent = "no image available";
    };
    img.src = bat.imageUrl;
    attribution.textContent = bat.imageAttribution || "";
  } else {
    img.classList.add("hidden");
    placeholder.classList.remove("hidden");
    placeholder.querySelector("span")!.textContent = "no image available";
    attribution.textContent = "";
  }
}

function reveal(type: RevealType): void {
  document.getElementById(`answer-${type}`)!.classList.add("visible");
  (document.getElementById(`btn-${type}`) as HTMLButtonElement).disabled = true;
}

function nextBat(): void {
  currentIndex++;
  if (currentIndex >= bats.length) {
    currentIndex = 0;
    shuffle(bats);
  }
  showBat();
}

// --- Init ---
updateRegionButtons();
loadBats();
