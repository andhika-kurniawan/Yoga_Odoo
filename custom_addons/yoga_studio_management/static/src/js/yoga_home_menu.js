/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const THEME_STORAGE_KEY = "ys_backend_theme";

function applyBackendTheme(mode) {
    const isDark = mode !== "light";
    if (document.body) {
        document.body.classList.toggle("ys-backend-dark", isDark);
    }
    return isDark;
}

export class YogaHomeMenuOverlay extends Component {
    static template = "yoga_studio_management.YogaHomeMenuOverlay";

    setup() {
        this.menuService = useService("menu");
        this.searchInputRef = useRef("searchInput");

        const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY) || "dark";
        const initialDark = applyBackendTheme(savedTheme);
        const isRootOdoo =
            window.location.pathname === "/odoo" && !window.location.hash;

        this.state = useState({
            open: isRootOdoo,
            query: "",
            isDark: initialDark,
        });

        this._onToggleHome = () => this.toggleOpen();
        this._onToggleTheme = () => this.toggleTheme();
        this._onDocClickCapture = (ev) => {
            if (ev.shiftKey) {
                return;
            }
            const appsToggle = ev.target.closest(
                ".o_navbar_apps_menu .dropdown-toggle, .o_navbar_apps_menu > button"
            );
            if (appsToggle) {
                ev.preventDefault();
                ev.stopPropagation();
                this.toggleOpen();
            }
        };
        this._onKeyDown = (ev) => {
            if (ev.key === "Escape" && this.state.open) {
                ev.preventDefault();
                this.close();
            } else if (ev.altKey && (ev.key === "h" || ev.key === "H")) {
                ev.preventDefault();
                this.toggleOpen();
            }
        };

        onMounted(() => {
            applyBackendTheme(window.localStorage.getItem(THEME_STORAGE_KEY) || "dark");
            window.addEventListener("yoga:toggle-home-menu", this._onToggleHome);
            window.addEventListener("yoga:toggle-dark-mode", this._onToggleTheme);
            document.addEventListener("click", this._onDocClickCapture, true);
            document.addEventListener("keydown", this._onKeyDown);
            if (this.state.open) {
                this._focusSearchSoon();
            }
        });

        onWillUnmount(() => {
            window.removeEventListener("yoga:toggle-home-menu", this._onToggleHome);
            window.removeEventListener("yoga:toggle-dark-mode", this._onToggleTheme);
            document.removeEventListener("click", this._onDocClickCapture, true);
            document.removeEventListener("keydown", this._onKeyDown);
        });
    }

    _focusSearchSoon() {
        window.setTimeout(() => {
            if (this.searchInputRef.el) {
                this.searchInputRef.el.focus();
            }
        }, 40);
    }

    get companyName() {
        const companySvc = this.env.services && this.env.services.company;
        if (companySvc && companySvc.currentCompany && companySvc.currentCompany.name) {
            return companySvc.currentCompany.name;
        }
        return "KYM'S YOGA";
    }

    get apps() {
        try {
            return this.menuService.getApps() || [];
        } catch {
            return [];
        }
    }

    get filteredApps() {
        const q = (this.state.query || "").trim().toLowerCase();
        if (!q) {
            return this.apps;
        }
        return this.apps.filter((app) =>
            (app.name || "").toLowerCase().includes(q)
        );
    }

    get currentAppId() {
        try {
            const cur = this.menuService.getCurrentApp();
            return cur ? cur.id : null;
        } catch {
            return null;
        }
    }

    getAppIconSrc(app) {
        if (app.webIconData) {
            if (app.webIconData.startsWith("data:")) {
                return app.webIconData;
            }
            const mime = app.webIconDataMimetype || "image/png";
            return `data:${mime};base64,${app.webIconData}`;
        }
        if (app.webIcon && app.webIcon.includes(",")) {
            const parts = app.webIcon.split(",");
            if (parts.length === 2) {
                return `/${parts[0].trim()}/${parts[1].trim()}`;
            }
        }
        return "/yoga_studio_management/static/description/icon.png";
    }

    onIconError(ev) {
        const img = ev.target;
        if (img && !img.dataset.fallbackApplied) {
            img.dataset.fallbackApplied = "1";
            img.src = "/yoga_studio_management/static/description/icon.png";
        }
    }

    toggleOpen() {
        this.state.open = !this.state.open;
        if (this.state.open) {
            this.state.query = "";
            this._focusSearchSoon();
        }
    }

    close() {
        this.state.open = false;
    }

    toggleTheme() {
        const nextMode = this.state.isDark ? "light" : "dark";
        window.localStorage.setItem(THEME_STORAGE_KEY, nextMode);
        this.state.isDark = applyBackendTheme(nextMode);
        window.dispatchEvent(
            new CustomEvent("yoga:theme-synced", { detail: { isDark: this.state.isDark } })
        );
    }

    onSelectApp(app) {
        this.menuService.selectMenu(app);
        this.state.open = false;
    }

    onSearchInput(ev) {
        this.state.query = ev.target.value;
    }

    onSearchKeyDown(ev) {
        if (ev.key === "Enter" && this.filteredApps.length > 0) {
            ev.preventDefault();
            this.onSelectApp(this.filteredApps[0]);
        }
    }
}

export class YogaHomeSystrayItem extends Component {
    static template = "yoga_studio_management.YogaHomeSystrayItem";

    setup() {
        const savedTheme = window.localStorage.getItem(THEME_STORAGE_KEY) || "dark";
        this.state = useState({
            isDark: savedTheme !== "light",
        });

        this._onThemeSynced = (ev) => {
            if (ev.detail && typeof ev.detail.isDark === "boolean") {
                this.state.isDark = ev.detail.isDark;
            }
        };

        onMounted(() => {
            window.addEventListener("yoga:theme-synced", this._onThemeSynced);
        });

        onWillUnmount(() => {
            window.removeEventListener("yoga:theme-synced", this._onThemeSynced);
        });
    }

    openHomeMenu() {
        window.dispatchEvent(new CustomEvent("yoga:toggle-home-menu"));
    }

    toggleDarkMode() {
        window.dispatchEvent(new CustomEvent("yoga:toggle-dark-mode"));
    }
}

registry.category("main_components").add("yoga_studio_management.YogaHomeMenuOverlay", {
    Component: YogaHomeMenuOverlay,
});

registry.category("systray").add(
    "yoga_studio_management.YogaHomeSystrayItem",
    { Component: YogaHomeSystrayItem },
    { sequence: 95 }
);
