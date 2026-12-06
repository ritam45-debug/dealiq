import {
  BarChart3,
  Building2,
  Database,
  Gavel,
  LayoutGrid,
  Layers,
  Merge,
  Scale,
  Search,
  Settings,
  ShieldAlert,
  type LucideIcon,
} from "lucide-react";

// IDs must match backend/app/services/modules.py. Status comes from the API.
export interface NavItem {
  id: string;
  label: string;
  href: string;
  icon: LucideIcon;
  number?: number;
}

export const NAV_TOP: NavItem[] = [{ id: "overview", label: "Overview", href: "/", icon: LayoutGrid }];

// The eight modules follow the deal workflow, so they are numbered.
export const NAV_MODULES: NavItem[] = [
  { id: "origination", label: "Deal Origination", href: "/origination", icon: Search, number: 1 },
  { id: "intelligence", label: "Company Intelligence", href: "/intelligence", icon: Building2, number: 2 },
  { id: "analysis", label: "Financial Analysis", href: "/analysis", icon: BarChart3, number: 3 },
  { id: "valuation", label: "Valuation Centre", href: "/valuation", icon: Scale, number: 4 },
  { id: "synergies", label: "Synergy Analysis", href: "/synergies", icon: Merge, number: 5 },
  { id: "risk", label: "Risk Intelligence", href: "/risk", icon: ShieldAlert, number: 6 },
  { id: "structuring", label: "Deal Structuring", href: "/structuring", icon: Layers, number: 7 },
  { id: "committee", label: "Investment Committee", href: "/committee", icon: Gavel, number: 8 },
];

export const NAV_BOTTOM: NavItem[] = [
  { id: "data-sources", label: "Data Sources", href: "/data-sources", icon: Database },
  { id: "settings", label: "Settings", href: "/settings", icon: Settings },
];

export const MODULE_IDS = NAV_MODULES.map((m) => m.id);
