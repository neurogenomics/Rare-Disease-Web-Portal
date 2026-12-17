import { useState, useRef, useEffect } from "react";
import BackgroundAnimation from "../components/BackgroundAnimation";
import { Layout } from "antd";
import Header from "../components/utilities/Header";
import {
    KeyboardArrowDown,
    CircleOutlined,
    Circle,
    SearchOutlined,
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
import { useNavigate } from "react-router-dom";
import ExamplesSection from "../components/HomeExamples";

const { Content } = Layout;

const searchOptions = [
    {
        key: "phenotype",
        title: "Phenotype",
        icon: <BsFileEarmarkMedicalFill />,
        description:
            "Search an HPO phenotype term to inspect signed cell-type associations, diseases, and genes",
        path: "/phenotype",
    },
    {
        key: "celltype",
        title: "Cell Type",
        icon: <FaDisease />,
        description:
            "Search an exact atlas cell type to explore linked HPO phenotypes and specific genes",
        path: "/celltype",
    },
    {
        key: "gene",
        title: "Gene",
        icon: <FaDna />,
        description:
            "Search a gene identifier to inspect cell-type expression specificity, diseases, and phenotypes",
        path: "/gene",
    },
    {
        key: "severity",
        title: "Severity",
        icon: <FaHeadSideMask />,
        description:
            "Filter phenotypes by clinical severity tiers and occurrence of key clinical characteristics",
        path: "/severity",
    },
    {
        key: "discover",
        title: "Discovery Queries",
        icon: <FaCompass />,
        description:
            "Genome-wide LoF, cell-type specificity, ClinGen dosage, and single-AAV replacement queries",
        path: "/discover",
    },
    {
        key: "benchmark",
        title: "Therapy & VUS Benchmark",
        icon: <FaChartBar />,
        description:
            "Status-blind clinical trial enrichment and prospective temporal/GenCC/burden VUS validation",
        path: "/benchmark",
    },
    {
        key: "geneTherapy",
        title: "Gene Therapy & Modalities",
        icon: <FaSyringe />,
        description:
            "Evaluate 22 therapeutic modality requirement ledgers, cargo budgets, and mechanism gates",
        path: "/gene-therapy",
    },
    {
        key: "evidence",
        title: "Evidence & Approved Therapies",
        icon: <MdBiotech />,
        description:
            "Browse 86 curated clinical treatments, trial endpoints, and ClinVar germline variants",
        path: "/evidence",
    },
];

export default function HomePage() {
    const navigate = useNavigate();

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
        const labels = ["Overview", "Portal Pillars", "Examples"];
        return (
            <div
                className="z-10 fixed hidden sm:flex flex-col gap-2 right-4 md:right-7 top-1/2 -translate-y-1/2 text-purple-200"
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
                        className="p-0.5 text-purple-200 hover:text-white transition-colors bg-transparent border-0 cursor-pointer flex items-center justify-center"
                    >
                        {activeScrollPage === i ? (
                            <Circle style={{ fontSize: "10px" }} />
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
            <div className="fixed top-0 left-0 w-full z-20">
                <Header activePageKey="home" />
            </div>
            <Layout className="w-full max-w-full overflow-x-hidden bg-slate-900">
                <div className="fixed inset-0 pt-[60px] z-0 overflow-hidden bg-slate-900">
                    <BackgroundAnimation homePage={true} />
                </div>
                {scrollIndicator()}
                <Content
                    className="text-purple-50 z-10 relative w-full h-screen overflow-y-auto overflow-x-hidden scroll-smooth md:snap-y md:snap-mandatory"
                    style={{ scrollbarWidth: "none" }}
                >
                    <section
                        ref={refIntro}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-10 md:max-w-3xl lg:max-w-4xl md:snap-center md:snap-always"
                    >
                        <div
                            id="intro"
                            className="backdrop-blur-sm bg-black/35 p-5 sm:p-8 rounded-xl shadow-2xl border border-purple-400/20"
                        >
                            <div className="font-mono text-purple-50">
                                <span className="inline-block text-xs uppercase tracking-widest text-purple-200 bg-purple-500/20 border border-purple-400/30 rounded-full px-3 py-1 mb-3">
                                    Single-Cell Rare Disease &amp; Therapeutic Evidence Portal
                                </span>
                                <h1 className="text-2xl sm:text-3xl lg:text-5xl font-bold tracking-tight">
                                    <span className="bg-clip-text text-transparent bg-gradient-to-r from-purple-300 to-indigo-300">
                                        A Comprehensive Browser for
                                    </span>
                                </h1>
                                <h2 className="text-lg sm:text-xl lg:text-3xl font-semibold mt-2 mb-4 lg:mb-6 leading-tight text-purple-50">
                                    Uncovering Disease, Gene and Cell Type
                                    Associations
                                </h2>
                            </div>

                            <div className="space-y-3 lg:space-y-4 text-sm sm:text-base lg:text-lg text-purple-50/95">
                                <p className="leading-relaxed">
                                    Welcome to the{" "}
                                    <span className="text-purple-300 font-medium">
                                        Rare Disease Web Portal
                                    </span>
                                    , an integrated platform connecting rare
                                    diseases, genes, ClinVar variants, single-cell
                                    atlases, and empirical therapeutic evidence.
                                </p>

                                <p className="leading-relaxed">
                                    Our portal maps{" "}
                                    <span className="text-purple-300 font-medium">
                                        1,427 cell populations across 3 atlases
                                    </span>{" "}
                                    (77 DescartesHuman + 124 HumanCellLandscape +{" "}
                                    <span className="text-purple-300 font-medium">
                                        1,226 CellWeaver scBaseCount
                                    </span>{" "}
                                    whole-body populations) across{" "}
                                    <span className="text-purple-300 font-medium">
                                        10,362 cell-typed phenotypes
                                    </span>
                                    ,{" "}
                                    <span className="text-purple-300 font-medium">
                                        8,628 rare diseases
                                    </span>
                                    , and{" "}
                                    <span className="text-purple-300 font-medium">
                                        5,285 indexed HPO genes
                                    </span>
                                    .
                                </p>

                                <p className="leading-relaxed">
                                    Run genome-wide discovery queries across{" "}
                                    <span className="text-purple-300 font-medium">
                                        22 therapeutic modalities
                                    </span>
                                    , inspect{" "}
                                    <span className="text-purple-300 font-medium">
                                        86 curated clinical treatments
                                    </span>
                                    , and audit status-blind trial and prospective
                                    VUS validation benchmarks.
                                </p>
                            </div>

                            <div className="flex flex-col sm:flex-row gap-3 sm:gap-5 mt-6 lg:mt-8">
                                <button
                                    type="button"
                                    onClick={() =>
                                        refSearch.current?.scrollIntoView({
                                            behavior: "smooth",
                                        })
                                    }
                                    className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white font-bold py-3 px-6 flex-grow rounded-lg transition-all duration-200 transform hover:scale-[1.02] shadow-lg flex items-center justify-center"
                                >
                                    <span>
                                        Start Searching{" "}
                                        <SearchOutlined
                                            className="-mr-1 ml-1 -mt-[1px]"
                                            fontSize="small"
                                        />
                                    </span>
                                </button>
                                <button
                                    type="button"
                                    onClick={() =>
                                        refExplore.current?.scrollIntoView({
                                            behavior: "smooth",
                                        })
                                    }
                                    className="bg-purple-950/60 hover:bg-purple-900/70 border border-purple-400/35 text-purple-100 font-bold py-3 px-6 sm:px-8 rounded-lg transition-all duration-200 transform hover:scale-[1.02] shadow-lg flex items-center justify-center"
                                >
                                    <span>
                                        View Examples{" "}
                                        <KeyboardArrowDown className="-mr-1 -mt-0.5" />
                                    </span>
                                </button>
                            </div>
                        </div>
                    </section>

                    <section
                        ref={refSearch}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-10 max-w-7xl md:snap-center md:snap-always"
                    >
                        <div className="backdrop-blur-sm bg-black/35 p-5 sm:p-7 rounded-xl shadow-2xl border border-purple-400/20 w-full">
                            <div className="text-2xl lg:text-4xl font-semibold mt-1 mb-1 leading-tight bg-clip-text text-transparent bg-gradient-to-r from-purple-300 to-indigo-300">
                                Search &amp; Workbench Pillars
                            </div>
                            <div className="mb-4 text-sm sm:text-base text-purple-100/90">
                                All 8 biological explorers, discovery queries,
                                benchmarks, and curated evidence tools — one
                                click away
                            </div>
                            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4">
                                {searchOptions.map((item) => (
                                    <button
                                        key={item.key}
                                        type="button"
                                        className="flex flex-col text-left cursor-pointer bg-purple-900/45 hover:bg-purple-800/60 rounded-2xl p-4 sm:p-5 hover:scale-[1.02] transition-all duration-200 border border-purple-400/20 hover:border-purple-300/45 shadow-lg"
                                        onClick={() => navigate(item.path)}
                                    >
                                        <div className="flex items-center gap-3 mb-2.5">
                                            <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-purple-700/50 border border-purple-300/25 text-purple-100 shrink-0 text-xl">
                                                {item.icon}
                                            </div>
                                            <div className="font-bold text-base sm:text-lg text-purple-50 leading-snug">
                                                {item.title}
                                            </div>
                                        </div>
                                        <div className="text-xs sm:text-sm text-purple-100/85 leading-relaxed">
                                            {item.description}
                                        </div>
                                    </button>
                                ))}
                            </div>
                            <div className="text-center mt-5">
                                <button
                                    type="button"
                                    className="inline-flex items-center text-sm sm:text-base text-purple-300 hover:text-purple-100 cursor-pointer bg-transparent border-0"
                                    onClick={() =>
                                        refExplore.current?.scrollIntoView({
                                            behavior: "smooth",
                                        })
                                    }
                                >
                                    Not sure? View interactive examples{" "}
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
