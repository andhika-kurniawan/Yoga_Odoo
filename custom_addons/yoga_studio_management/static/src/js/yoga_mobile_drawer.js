(function () {
    "use strict";

    function initYogaMobileDrawer() {
        var headerInner = document.querySelector(".ys-header-inner");
        if (!headerInner) {
            return;
        }

        var openBtn = document.getElementById("ysMobileMenuOpen");
        if (!openBtn) {
            openBtn = document.createElement("button");
            openBtn.type = "button";
            openBtn.id = "ysMobileMenuOpen";
            openBtn.className = "ys-mobile-menu-btn";
            openBtn.setAttribute("aria-label", "Buka menu navigasi");
            openBtn.setAttribute("aria-expanded", "false");
            openBtn.setAttribute("aria-controls", "ysMobileSidebar");
            openBtn.innerHTML =
                '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">' +
                '<line x1="3" y1="6" x2="21" y2="6"></line>' +
                '<line x1="3" y1="12" x2="21" y2="12"></line>' +
                '<line x1="3" y1="18" x2="21" y2="18"></line>' +
                "</svg>";
            headerInner.appendChild(openBtn);
        }

        var backdrop = document.getElementById("ysDrawerBackdrop");
        if (!backdrop) {
            backdrop = document.createElement("div");
            backdrop.id = "ysDrawerBackdrop";
            backdrop.className = "ys-drawer-backdrop";
            backdrop.setAttribute("aria-hidden", "true");
            document.body.appendChild(backdrop);
        }

        var drawer = document.getElementById("ysMobileSidebar");
        if (!drawer) {
            var brandEl = headerInner.querySelector(".ys-brand");
            var brandText = brandEl ? brandEl.textContent.trim() : "KYM'S YOGA";

            drawer = document.createElement("aside");
            drawer.id = "ysMobileSidebar";
            drawer.className = "ys-mobile-drawer";
            drawer.setAttribute("aria-label", "Menu Navigasi Mobile");
            drawer.setAttribute("aria-hidden", "true");

            var head = document.createElement("div");
            head.className = "ys-drawer-head";

            var dBrand = document.createElement("a");
            dBrand.href = "/";
            dBrand.className = "ys-drawer-brand";
            dBrand.textContent = brandText || "KYM'S YOGA";

            var closeEl = document.createElement("button");
            closeEl.type = "button";
            closeEl.id = "ysMobileMenuClose";
            closeEl.className = "ys-drawer-close";
            closeEl.setAttribute("aria-label", "Tutup menu");
            closeEl.innerHTML =
                '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true">' +
                '<line x1="6" y1="6" x2="18" y2="18"></line>' +
                '<line x1="18" y1="6" x2="6" y2="18"></line>' +
                "</svg>";

            head.appendChild(dBrand);
            head.appendChild(closeEl);
            drawer.appendChild(head);

            var navWrap = document.createElement("nav");
            navWrap.className = "ys-drawer-nav";
            navWrap.setAttribute("aria-label", "Daftar Halaman");
            headerInner.querySelectorAll(".ys-nav a").forEach(function (a) {
                var item = document.createElement("a");
                item.href = a.getAttribute("href") || "/";
                item.textContent = a.textContent.trim();
                item.className =
                    "ys-drawer-link" + (a.classList.contains("is-active") ? " is-active" : "");
                navWrap.appendChild(item);
            });
            drawer.appendChild(navWrap);

            var foot = document.createElement("div");
            foot.className = "ys-drawer-footer";
            headerInner.querySelectorAll(".ys-nav-actions a").forEach(function (a) {
                var btn = document.createElement("a");
                btn.href = a.getAttribute("href") || "/";
                btn.textContent = a.textContent.trim();
                btn.className = a.classList.contains("ys-btn-primary")
                    ? "ys-btn-primary ys-btn-touch w-100"
                    : "ys-btn-outline ys-btn-touch w-100";
                foot.appendChild(btn);
            });
            drawer.appendChild(foot);
            document.body.appendChild(drawer);
        }

        if (drawer.dataset.ysInit) {
            return;
        }
        drawer.dataset.ysInit = "1";

        var closeBtn = document.getElementById("ysMobileMenuClose");

        function setDrawerOpen(isOpen) {
            drawer.classList.toggle("is-open", isOpen);
            backdrop.classList.toggle("is-open", isOpen);
            document.body.classList.toggle("ys-drawer-locked", isOpen);
            openBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
            drawer.setAttribute("aria-hidden", isOpen ? "false" : "true");
            if (isOpen && closeBtn) {
                closeBtn.focus();
            }
        }

        openBtn.addEventListener("click", function () {
            setDrawerOpen(true);
        });
        if (closeBtn) {
            closeBtn.addEventListener("click", function () {
                setDrawerOpen(false);
            });
        }
        backdrop.addEventListener("click", function () {
            setDrawerOpen(false);
        });
        drawer.querySelectorAll("a").forEach(function (link) {
            link.addEventListener("click", function () {
                setDrawerOpen(false);
            });
        });
        document.addEventListener("keydown", function (ev) {
            if (ev.key === "Escape" && drawer.classList.contains("is-open")) {
                setDrawerOpen(false);
                openBtn.focus();
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initYogaMobileDrawer);
    } else {
        initYogaMobileDrawer();
    }
})();
