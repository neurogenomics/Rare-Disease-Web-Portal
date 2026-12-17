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
    compare: "/compare",
    phenotype: "/phenotype",
    celltype: "/celltype",
    gene: "/gene",
    severity: "/severity",
    "gene-browser": "/gene-browser",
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
        children: [
            { key: "compare", label: "Compare Atlases" },
            { key: "phenotype", label: "By Phenotype" },
            { key: "celltype", label: "By Cell Type" },
            { key: "gene", label: "By Gene" },
            { key: "severity", label: "By Severity" },
            { key: "gene-browser", label: "Gene Browser" },
        ],
    },
    { key: "discover", label: "Discovery" },
    { key: "benchmark", label: "Benchmark" },
    {
        key: "evidence",
        label: "Evidence",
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
    if (pathname === "/compare") return "compare";
    if (pathname.startsWith("/phenotype")) return "phenotype";
    if (pathname.startsWith("/celltype")) return "celltype";
    if (pathname.startsWith("/gene-browser")) return "gene-browser";
    if (pathname.startsWith("/gene-therapy")) return "gene-therapy-targets";
    if (pathname.startsWith("/gene")) return "gene";
    if (pathname.startsWith("/severity")) return "severity";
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
                    colorPrimary: "#8b5cf6",
                    colorLink: "#6d28d9",
                    borderRadius: 8,
                },
                components: {
                    Menu: {
                        darkItemColor: "#111827",
                        darkItemSelectedBg: "#8b5cf6",
                        darkItemSelectedColor: "#ffffff",
                        darkSubMenuItemBg: "#ffffff",
                        darkPopupBg: "#ffffff",
                        subMenuItemBg: "#ffffff",
                        subMenuItemSelectedColor: "#8b5cf6",
                        darkItemHoverColor: "#8b5cf6",
                        darkItemHoverBg: "#f5f3ff",
                        itemColor: "#111827",
                        itemHoverColor: "#8b5cf6",
                        itemHoverBg: "#f5f3ff",
                        itemSelectedColor: "#ffffff",
                        itemSelectedBg: "#8b5cf6",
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
                    theme="dark"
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
                styles={{
                    header: {
                        borderBottom: "1px solid #ede9fe",
                    },
                    body: {
                        padding: "10px 8px",
                    },
                }}
            >
                <Menu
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
