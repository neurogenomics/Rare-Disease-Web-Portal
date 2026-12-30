/* eslint-disable react/prop-types */
import { useEffect, useMemo, useState } from "react";
import { ConfigProvider, Drawer, Layout, Menu } from "antd";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Menu as MenuIcon } from "@mui/icons-material";
import MainLogo from "./MainLogo";
import "../../styles/portal-nav.css";

const { Header } = Layout;

const KEY_TO_PATH = {
    home: "/",
    phenotype: "/phenotype",
    celltype: "/celltype",
    gene: "/gene",
    severity: "/severity",
    "gene-browser": "/gene-browser",
    opportunities: "/prioritize/opportunities",
    biologics: "/prioritize/biologics",
    census: "/prioritize/census",
    discover: "/discover",
    benchmark: "/benchmark",
    "approved-therapies": "/evidence",
    variants: "/evidence?tab=variants",
    "gene-therapy-targets": "/evidence?tab=modalities",
    methods: "/evidence?tab=methods",
    publications: "/publications",
    about: "/about",
};

const MENU_ITEMS = [
    { key: "home", label: "Home" },
    {
        key: "explore",
        label: "Explore",
        popupClassName: "rd-header-submenu-popup",
        children: [
            { key: "phenotype", label: "By Phenotype" },
            { key: "celltype", label: "By Cell Type" },
            { key: "gene", label: "By Gene" },
            { key: "severity", label: "By Severity" },
            { key: "census", label: "Rare Disease Census" },
            { key: "biologics", label: "Biologics Prioritisation" },
            { key: "gene-browser", label: "Gene Browser" },
        ],
    },
    { key: "opportunities", label: "Therapeutics" },
    { key: "discover", label: "Discovery" },
    { key: "benchmark", label: "Benchmark" },
    {
        key: "evidence",
        label: "Evidence",
        popupClassName: "rd-header-submenu-popup",
        children: [
            { key: "approved-therapies", label: "Treatment Evidence" },
            { key: "variants", label: "Genes & Variants" },
            { key: "gene-therapy-targets", label: "Modality Requirements" },
            { key: "methods", label: "Methods & Coverage" },
        ],
    },
    { key: "publications", label: "Publications" },
    { key: "about", label: "About" },
];

function inferActiveKey(pathname, search) {
    if (pathname === "/") return "home";
    if (pathname.startsWith("/phenotype")) return "phenotype";
    if (pathname.startsWith("/celltype")) return "celltype";
    if (pathname.startsWith("/gene-browser")) return "gene-browser";
    if (pathname.startsWith("/gene-therapy")) return "gene-therapy-targets";
    if (pathname.startsWith("/gene")) return "gene";
    if (pathname.startsWith("/severity")) return "severity";
    if (pathname.startsWith("/prioritize/opportunities")) return "opportunities";
    if (pathname.startsWith("/prioritize/biologics")) return "biologics";
    if (pathname.startsWith("/prioritize/census")) return "census";
    if (pathname.startsWith("/discover")) return "discover";
    if (pathname.startsWith("/benchmark")) return "benchmark";
    if (pathname.startsWith("/approved-therapies")) return "approved-therapies";
    if (pathname.startsWith("/variants")) return "variants";
    if (pathname.startsWith("/publications")) return "publications";
    if (pathname.startsWith("/about")) return "about";
    if (pathname.startsWith("/evidence")) {
        const tab = new URLSearchParams(search).get("tab");
        if (tab === "variants") return "variants";
        if (tab === "modalities") return "gene-therapy-targets";
        if (tab === "methods") return "methods";
        return "approved-therapies";
    }
    return "home";
}

const CustomHeader = ({ activePageKey }) => {
    const navigate = useNavigate();
    const location = useLocation();
    const [drawerOpen, setDrawerOpen] = useState(false);

    const selectedKey = useMemo(
        () => activePageKey || inferActiveKey(location.pathname, location.search),
        [activePageKey, location.pathname, location.search]
    );

    useEffect(() => {
        setDrawerOpen(false);
    }, [location.pathname, location.search]);

    const handleMenuClick = (e) => {
        const path = KEY_TO_PATH[e.key];
        if (path) {
            setDrawerOpen(false);
            navigate(path);
        }
    };

    return (
        <ConfigProvider
            theme={{
                token: {
                    colorPrimary: "#7c3aed",
                    colorLink: "#6d28d9",
                    colorText: "#0f172a",
                    borderRadius: 8,
                },
                components: {
                    Menu: {
                        itemBg: "transparent",
                        subMenuItemBg: "#ffffff",
                        popupBg: "#ffffff",
                        itemColor: "#1e293b",
                        itemHoverColor: "#6d28d9",
                        itemHoverBg: "#f5f3ff",
                        itemSelectedColor: "#6d28d9",
                        itemSelectedBg: "#f5f3ff",
                        horizontalItemHoverColor: "#6d28d9",
                        horizontalItemHoverBg: "#f5f3ff",
                        horizontalItemSelectedColor: "#6d28d9",
                        horizontalItemSelectedBg: "#f5f3ff",
                        subMenuItemSelectedColor: "#6d28d9",
                        activeBarHeight: 2,
                        activeBarBorderWidth: 0,
                        horizontalLineHeight: "40px",
                    },
                    Layout: {
                        headerHeight: 60,
                    },
                },
            }}
        >
            <Header className="rd-antd-header">
                <Link
                    to="/"
                    className="rd-logo-link"
                    aria-label="Rare Disease Celltyping Portal home"
                >
                    <MainLogo />
                </Link>

                <Menu
                    theme="light"
                    mode="horizontal"
                    selectedKeys={[selectedKey]}
                    items={MENU_ITEMS}
                    className="header-menu rd-desktop-menu"
                    onClick={handleMenuClick}
                    disabledOverflow={true}
                />

                <button
                    type="button"
                    className="rd-mobile-menu-btn"
                    aria-label="Open navigation menu"
                    aria-expanded={drawerOpen}
                    onClick={() => setDrawerOpen(true)}
                >
                    <MenuIcon fontSize="small" />
                    <span>Menu</span>
                </button>
            </Header>

            <Drawer
                title={
                    <span className="rd-drawer-title">
                        Rare Disease Portal
                    </span>
                }
                placement="right"
                open={drawerOpen}
                onClose={() => setDrawerOpen(false)}
                width={290}
                rootClassName="rd-mobile-nav-drawer"
                styles={{
                    header: {
                        borderBottom: "1px solid rgba(15, 23, 42, 0.08)",
                        background: "#ffffff",
                    },
                    body: {
                        padding: "10px 8px",
                        background: "#ffffff",
                        overflowX: "hidden",
                    },
                }}
            >
                <Menu
                    theme="light"
                    mode="inline"
                    selectedKeys={[selectedKey]}
                    defaultOpenKeys={["explore", "evidence"]}
                    items={MENU_ITEMS}
                    onClick={handleMenuClick}
                    className="rd-mobile-drawer-menu"
                    style={{ borderInlineEnd: "none" }}
                />
            </Drawer>
        </ConfigProvider>
    );
};

export default CustomHeader;
