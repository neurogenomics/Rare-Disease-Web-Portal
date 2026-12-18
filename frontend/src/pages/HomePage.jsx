import { useState, useRef, useEffect } from "react";
import { phenotypeHref } from "../lib/atlasComparison";
import BackgroundAnimation from "../components/BackgroundAnimation";
import { Layout } from "antd";
import Header from "../components/utilities/Header";
import {
    KeyboardArrowDown,
    CircleOutlined,
    Circle,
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

const searchOptions = [
    {
        key: "phenotype",
        title: "Phenotype",
        icon: <BsFileEarmarkMedicalFill />,
        description:
            "Search an HPO phenotype term to inspect positive cell-type enrichments, diseases, and genes",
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
            "HPO gene panel, LoF, cell-type specificity, ClinGen dosage, and single-AAV replacement queries",
        path: "/discover",
    },
    {
        key: "benchmark",
        title: "Therapy & VUS Benchmark",
        icon: <FaChartBar />,
        description:
            "Status-blind clinical trial enrichment and gene-level hold-out and negative controls",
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
                            <AtlasSearch catalogue={catalogue}/>
                            <div className="atlas-examples">
                                <Link to={phenotypeHref('HP:0001638')}>Cardiomyopathy</Link>
                                <Link to={phenotypeHref('HP:0000556')}>Retinal dystrophy</Link>
                                <Link to={phenotypeHref('HP:0005110')}>Atrial fibrillation</Link>
                            </div>
                            <Link className="atlas-new" to="/phenotype">Explore what scBaseCount adds →</Link>
                            <button onClick={() => refSearch.current?.scrollIntoView()}>All tools <KeyboardArrowDown/></button>
                        </div>
                    </section>

                    <section
                        ref={refSearch}
                        className="home-snap-section min-h-screen flex flex-col justify-center px-4 sm:px-8 lg:px-16 pt-20 pb-10 max-w-7xl md:snap-center md:snap-always"
                    >
                        <div className="backdrop-blur-sm bg-black/35 p-5 sm:p-7 rounded-xl shadow-2xl border border-purple-400/20 w-full">
                            <div className="text-2xl lg:text-4xl font-semibold mt-1 mb-1 leading-tight bg-clip-text text-transparent bg-gradient-to-r from-purple-300 to-indigo-300">
                                Explore the portal
                            </div>
                            <div className="mb-4 text-sm sm:text-base text-purple-100/90">
                                Follow a phenotype, cell or gene into the evidence.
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
