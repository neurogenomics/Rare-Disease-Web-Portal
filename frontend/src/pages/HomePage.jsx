import { useState, useRef, useEffect } from "react";
import { phenotypeHref } from "../lib/atlasComparison";
import BackgroundAnimation from "../components/BackgroundAnimation";
import { Layout } from "antd";
import Header from "../components/utilities/Header";
import {
    KeyboardArrowDown,
    CircleOutlined,
    Circle,
    ArrowForward,
} from "@mui/icons-material";
import {
    FaChartBar,
    FaCompass,
    FaDisease,
    FaDna,
    FaHeadSideMask,
    FaSyringe,
} from "react-icons/fa";
import { BsFileEarmarkMedicalFill } from "react-icons/bs";
import { MdBiotech } from "react-icons/md";
import { useCatalogue } from "../lib/useCatalogue";
import AtlasSearch from "../components/AtlasSearch";
import { Link, useNavigate } from "react-router-dom";
import ExamplesSection from "../components/HomeExamples";

const { Content } = Layout;

const HERO_STATS = [
    { value: "1,427", label: "cell populations" },
    { value: "3", label: "atlases" },
    { value: "10,362", label: "phenotypes" },
    { value: "5,285", label: "HPO genes" },
];

const searchOptions = [
    {
        key: "phenotype",
        title: "Phenotype",
        tag: "Explorer",
        icon: <BsFileEarmarkMedicalFill />,
        description:
            "Search an HPO phenotype term to inspect positive cell-type enrichments, diseases, and genes",
        path: "/phenotype",
    },
    {
        key: "celltype",
        title: "Cell Type",
        tag: "Explorer",
        icon: <FaDisease />,
        description:
            "Search an exact atlas cell type to explore linked HPO phenotypes and specific genes",
        path: "/celltype",
    },
    {
        key: "gene",
        title: "Gene",
        tag: "Explorer",
        icon: <FaDna />,
        description:
            "Search a gene identifier to inspect cell-type expression specificity, diseases, and phenotypes",
        path: "/gene",
    },
    {
        key: "severity",
        title: "Severity",
        tag: "Clinical",
        icon: <FaHeadSideMask />,
        description:
            "Filter phenotypes by clinical severity tiers and occurrence of key clinical characteristics",
        path: "/severity",
    },
    {
        key: "discover",
        title: "Discovery Queries",
        tag: "Workbench",
        icon: <FaCompass />,
        description:
            "HPO gene panel, LoF, cell-type specificity, ClinGen dosage, and single-AAV replacement queries",
        path: "/discover",
    },
    {
        key: "benchmark",
        title: "Therapy & VUS Benchmark",
        tag: "Validation",
        icon: <FaChartBar />,
        description:
            "Status-blind clinical trial enrichment and gene-level hold-out and negative controls",
        path: "/benchmark",
    },
    {
        key: "geneTherapy",
        title: "Gene Therapy & Modalities",
        tag: "22 Families",
        icon: <FaSyringe />,
        description:
            "Evaluate 22 therapeutic modality requirement ledgers, cargo budgets, and mechanism gates",
        path: "/gene-therapy",
    },
    {
        key: "evidence",
        title: "Evidence & Approved Therapies",
        tag: "Curated",
        icon: <MdBiotech />,
        description:
            "Browse 86 curated clinical treatments, trial endpoints, and ClinVar germline variants",
        path: "/evidence",
    },
];

export default function HomePage() {
    const navigate = useNavigate();
    const catalogue = useCatalogue();

    const refIntro = useRef(null);
    const refSearch = useRef(null);
    const refExplore = useRef(null);
    const [activeScrollPage, setActiveScrollPage] = useState(0);
    const sectionRefs = [refIntro, refSearch, refExplore];

    useEffect(() => {
        document.title = "Rare Disease Celltyping Portal · Home";
    }, []);

    useEffect(() => {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        const index = parseInt(entry.target.dataset.index, 10);
                        if (!Number.isNaN(index)) {
                            setActiveScrollPage(index);
                        }
                    }
                });
            },
            {
                root: null,
                threshold: 0.55,
            }
        );

        const sections = document.querySelectorAll(".home-snap-section");
        sections.forEach((section, index) => {
            section.dataset.index = String(index);
            observer.observe(section);
        });

        return () => {
            sections.forEach((section) => {
                observer.unobserve(section);
            });
            observer.disconnect();
        };
    }, []);

    function scrollIndicator() {
        const labels = ["Overview", "Tools", "Examples"];
        return (
            <div
                className="z-10 fixed hidden sm:flex flex-col gap-2.5 right-4 md:right-7 top-1/2 -translate-y-1/2 text-violet-200/80"
                aria-label="Section navigation"
            >
                {labels.map((label, i) => (
                    <button
                        key={label}
                        type="button"
                        onClick={() =>
                            sectionRefs[i]?.current?.scrollIntoView({
                                behavior: "smooth",
                            })
                        }
                        aria-label={`Jump to ${label}`}
                        title={label}
                        className="p-1 text-violet-200/80 hover:text-white transition-colors bg-transparent border-0 cursor-pointer flex items-center justify-center"
                    >
                        {activeScrollPage === i ? (
                            <Circle style={{ fontSize: "10px", color: "#c4b5fd" }} />
                        ) : (
                            <CircleOutlined style={{ fontSize: "10px" }} />
                        )}
                    </button>
                ))}
            </div>
        );
    }

    return (
        <>
            <div className="fixed top-0 left-0 w-full z-40">
                <Header activePageKey="home" />
            </div>
            <Layout className="w-full max-w-full overflow-x-hidden bg-slate-900">
                <div className="fixed inset-0 pt-[60px] z-0 overflow-hidden bg-slate-900">
                    <BackgroundAnimation homePage={true} />
                </div>
                {scrollIndicator()}
                <Content
                    className="text-purple-50 z-10 relative w-full h-screen overflow-y-auto overflow-x-hidden scroll-smooth md:snap-y md:snap-proximity"
                    style={{ scrollbarWidth: "none" }}
                >
                    <section
                        ref={refIntro}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-10 md:max-w-3xl lg:max-w-4xl md:snap-center md:snap-always"
                    >
                        <div id="intro" className="atlas-intro">
                            <p className="atlas-kicker">Rare disease genomics</p>
                            <h1>Which cells link<br/> <span>genes to traits?</span></h1>
                            <p>Start with a phenotype. Compare the strongest signals across three single-cell atlases, then follow the genes into variant and treatment evidence.</p>

                            <div className="home-hero-stats" aria-label="Portal atlas and genome coverage">
                                {HERO_STATS.map((stat, idx) => (
                                    <span key={stat.label} className="inline-flex items-center gap-2.5">
                                        {idx > 0 && <span className="home-hero-stat-sep" aria-hidden="true" />}
                                        <span className="home-hero-stat">
                                            <strong>{stat.value}</strong>
                                            <span>{stat.label}</span>
                                        </span>
                                    </span>
                                ))}
                            </div>

                            <AtlasSearch catalogue={catalogue}/>
                            <div className="atlas-examples">
                                <Link to={phenotypeHref('HP:0001638')}>Cardiomyopathy</Link>
                                <Link to={phenotypeHref('HP:0000556')}>Retinal dystrophy</Link>
                                <Link to={phenotypeHref('HP:0005110')}>Atrial fibrillation</Link>
                            </div>
                            <Link className="atlas-new" to="/phenotype">Explore what scBaseCount adds →</Link>
                            <button
                                type="button"
                                onClick={() => refSearch.current?.scrollIntoView({ behavior: "smooth" })}
                            >
                                All tools <KeyboardArrowDown/>
                            </button>
                        </div>
                    </section>

                    <section
                        ref={refSearch}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-10 max-w-7xl md:snap-center md:snap-always"
                    >
                        <div className="backdrop-blur-md bg-slate-950/60 p-5 sm:p-7 rounded-2xl shadow-[0_24px_60px_rgba(2,6,23,0.55)] border border-violet-300/20 w-full">
                            <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
                                <div>
                                    <div className="text-xs font-semibold uppercase tracking-[0.16em] text-violet-300/90 mb-1">
                                        Scientific Modules
                                    </div>
                                    <div className="text-2xl lg:text-4xl font-bold tracking-tight leading-tight bg-clip-text text-transparent bg-gradient-to-r from-white via-violet-200 to-indigo-300">
                                        Explore the portal
                                    </div>
                                    <div className="mt-1 text-sm sm:text-base text-slate-300">
                                        Follow a phenotype, cell population, or gene directly into variant, modality, and trial evidence.
                                    </div>
                                </div>
                                <Link
                                    to="/discover"
                                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-semibold text-violet-100 bg-violet-600/80 hover:bg-violet-500 border border-violet-300/35 shadow-lg transition-all"
                                >
                                    <span>Launch Discovery Workbench</span>
                                    <ArrowForward style={{ fontSize: 15 }} />
                                </Link>
                            </div>
                            <button
                                type="button"
                                onClick={() => navigate("/prioritize")}
                                className="group w-full mb-4 text-left cursor-pointer rounded-2xl p-4 sm:p-5 bg-gradient-to-r from-violet-950/75 via-indigo-950/70 to-slate-900/80 hover:from-violet-900/80 hover:to-indigo-950/80 border border-violet-300/35 hover:border-violet-300/70 shadow-lg transition-all flex flex-col md:flex-row md:items-center justify-between gap-3"
                            >
                                <div className="flex items-start sm:items-center gap-3.5">
                                    <div className="flex items-center justify-center w-11 h-11 rounded-xl bg-gradient-to-br from-violet-500/40 to-indigo-500/30 border border-violet-300/40 text-violet-100 shrink-0 text-xl">
                                        <MdBiotech />
                                    </div>
                                    <div>
                                        <div className="flex flex-wrap items-center gap-2 mb-0.5">
                                            <span className="font-semibold text-base sm:text-lg text-white">
                                                Therapeutic Prioritisation Atlas
                                            </span>
                                            <span className="text-[10.5px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-violet-500/25 border border-violet-300/35 text-violet-100">
                                                16,583 Strata · 11 Actions · 14/14 Controls
                                            </span>
                                        </div>
                                        <div className="text-xs sm:text-sm text-slate-300 leading-relaxed">
                                            Compare competing therapeutic modalities side-by-side across 6 independent epistemic claims, inspect Unmet Need and upper-tail dosage hazards, and explore the VOI &amp; tech-unlock frontier.
                                        </div>
                                    </div>
                                </div>
                                <span className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-semibold text-violet-200 group-hover:text-white shrink-0">
                                    <span>Open Prioritisation Atlas</span>
                                    <ArrowForward style={{ fontSize: 16 }} />
                                </span>
                            </button>
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4">
                                {searchOptions.map((item) => (
                                    <button
                                        key={item.key}
                                        type="button"
                                        className="group home-tool-card flex flex-col text-left cursor-pointer rounded-2xl p-4 sm:p-5"
                                        onClick={() => navigate(item.path)}
                                    >
                                        <div className="flex items-start justify-between gap-2 mb-3">
                                            <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-gradient-to-br from-violet-500/30 to-indigo-500/20 border border-violet-300/25 group-hover:border-violet-300/60 text-violet-100 group-hover:text-white shrink-0 text-xl transition-colors">
                                                {item.icon}
                                            </div>
                                            <span className="text-[10.5px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-violet-500/15 border border-violet-300/20 text-violet-200/90">
                                                {item.tag}
                                            </span>
                                        </div>
                                        <div className="font-semibold text-base sm:text-[17px] text-slate-50 group-hover:text-white leading-snug mb-1.5 flex items-center justify-between gap-2">
                                            <span>{item.title}</span>
                                            <ArrowForward
                                                className="opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all text-violet-300 shrink-0"
                                                style={{ fontSize: 16 }}
                                            />
                                        </div>
                                        <div className="text-xs sm:text-[13px] text-slate-300/90 leading-relaxed">
                                            {item.description}
                                        </div>
                                    </button>
                                ))}
                            </div>
                            <div className="text-center mt-5">
                                <button
                                    type="button"
                                    className="inline-flex items-center text-sm sm:text-base font-medium text-violet-200 hover:text-white cursor-pointer bg-transparent border-0 transition-colors"
                                    onClick={() =>
                                        refExplore.current?.scrollIntoView({
                                            behavior: "smooth",
                                        })
                                    }
                                >
                                    Not sure where to start? View interactive examples{" "}
                                    <KeyboardArrowDown className="ml-1" />
                                </button>
                            </div>
                        </div>
                    </section>

                    <section
                        ref={refExplore}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-12 max-w-5xl md:snap-center md:snap-always"
                    >
                        <ExamplesSection />
                    </section>
                </Content>
            </Layout>
        </>
    );
}
