import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { ArrowForward, ArrowBack } from "@mui/icons-material";
import { BsFileEarmarkMedicalFill } from "react-icons/bs";
import { FaChartBar, FaCompass, FaDisease, FaDna, FaHeadSideMask } from "react-icons/fa";

const exampleData = [
    {
        id: 1,
        title: "Phenotype Exploration",
        badge: "HPO · Cell Associations",
        description: (
            <>
                Show me all the cells, diseases and genes associated with{" "}
                <span className="text-violet-300 font-semibold">
                    diabetic ketoacidosis
                </span>
                .
            </>
        ),
        path: "/phenotype?jump=HP%3A0001953&db_type=DescartesHuman",
        icon: <BsFileEarmarkMedicalFill className="text-2xl md:text-3xl" />,
    },
    {
        id: 2,
        title: "Cell Type Analysis",
        badge: "Atlas Profile · Specific Genes",
        description: (
            <>
                Show me phenotypes closely linked to{" "}
                <span className="text-violet-300 font-semibold">microglia</span>{" "}
                and genes that are highly active in these cells but not much in
                others.
            </>
        ),
        path: "/celltype?jump=Microglia&db_type=DescartesHuman&q_value=0.05",
        icon: <FaDisease className="text-2xl md:text-3xl" />,
    },
    {
        id: 3,
        title: "Gene Relationships",
        badge: "Gene · Multi-Atlas Specificity",
        description: (
            <>
                Show me how the{" "}
                <span className="text-violet-300 font-semibold">
                    TP53 tumor suppressor gene
                </span>{" "}
                relates to various cell types, diseases and phenotypes.
            </>
        ),
        path: "/gene?jump=7157",
        icon: <FaDna className="text-2xl md:text-3xl" />,
    },
    {
        id: 4,
        title: "Severity Search",
        badge: "Clinical Severity · Occurrence",
        description: (
            <>
                Show me all the phenotypes which are{" "}
                <span className="text-violet-300 font-semibold">
                    always associated with intellectual disability
                </span>{" "}
                but{" "}
                <span className="text-violet-300 font-semibold">
                    rarely cause death
                </span>
                . Additionally, only show phenotypes{" "}
                <span className="text-violet-300 font-semibold">
                    with associated cell types
                </span>
                .
            </>
        ),
        path: "/severity?intellectual_disability=33&death=01&impaired_mobility=03&physical_malformations=03&blindness=03&sensory_impairments=03&immunodeficiency=03&cancer=03&reduced_fertility=03&congenital_onset=03&severity_class=03&with1=true&without=false",
        icon: <FaHeadSideMask className="text-2xl md:text-3xl" />,
    },
    {
        id: 5,
        title: "Genome-Wide Discovery Query",
        badge: "Discovery · 6-Gate AAV Ledger",
        description: (
            <>
                Find{" "}
                <span className="text-violet-300 font-semibold">
                    seizure genes with ClinVar P/LP pLoF variants
                </span>{" "}
                highly expressed in{" "}
                <span className="text-violet-300 font-semibold">
                    excitatory neurons
                </span>{" "}
                that satisfy single-AAV cargo budgets and ClinGen dosage gates.
            </>
        ),
        path: "/discover?hpo=HP%3A0001250&atlas=DescartesHuman&cell=Excitatory_neurons&minPct=75&modality=aav-addition&vclass=plof&cellGate=supported&varGate=supported",
        icon: <FaCompass className="text-2xl md:text-3xl" />,
    },
    {
        id: 6,
        title: "Therapy & Prospective VUS Benchmark",
        badge: "Empirical Validation · Matched Nulls",
        description: (
            <>
                Inspect whether predicted cell types enrich for{" "}
                <span className="text-violet-300 font-semibold">
                    unseen post-freeze disease genes &amp; VUS proxies
                </span>{" "}
                (temporal HPO hold-out, GenCC dose-response with built-in
                negative control) and{" "}
                <span className="text-violet-300 font-semibold">
                    status-blind clinical trials
                </span>
                .
            </>
        ),
        path: "/benchmark?tab=vus-prior",
        icon: <FaChartBar className="text-2xl md:text-3xl" />,
    },
];

export default function ExamplesSection() {
    const navigate = useNavigate();
    const [activeExample, setActiveExample] = useState(0);
    const [autoplay, setAutoplay] = useState(true);

    useEffect(() => {
        let interval;
        if (autoplay) {
            interval = setInterval(() => {
                setActiveExample((prev) => (prev + 1) % exampleData.length);
            }, 6000);
        }
        return () => clearInterval(interval);
    }, [autoplay]);

    const handleDotClick = (index) => {
        setActiveExample(index);
        setAutoplay(false);
    };

    const handleArrowClick = (direction) => {
        setAutoplay(false);
        if (direction === "next") {
            setActiveExample((prev) => (prev + 1) % exampleData.length);
        } else {
            setActiveExample(
                (prev) => (prev - 1 + exampleData.length) % exampleData.length
            );
        }
    };

    const current = exampleData[activeExample];

    return (
        <div className="backdrop-blur-md bg-slate-950/60 p-5 sm:p-8 rounded-2xl shadow-[0_24px_60px_rgba(2,6,23,0.55)] border border-violet-300/20 flex flex-col w-full">
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-5 sm:mb-6">
                <div>
                    <div className="text-xs font-semibold uppercase tracking-[0.16em] text-violet-300/90 mb-1">
                        Guided Workflows
                    </div>
                    <div className="text-2xl lg:text-4xl font-bold tracking-tight leading-tight bg-clip-text text-transparent bg-gradient-to-r from-white via-violet-200 to-indigo-300">
                        Interactive Examples
                    </div>
                </div>
                <span className="text-xs sm:text-sm text-violet-200/90 font-mono px-2.5 py-1 rounded-full bg-slate-900/80 border border-violet-300/20">
                    {activeExample + 1} / {exampleData.length}
                </span>
            </div>

            <div
                className="flex-grow relative"
                onMouseEnter={() => setAutoplay(false)}
                onMouseLeave={() => setAutoplay(true)}
            >
                <AnimatePresence mode="wait">
                    <motion.div
                        key={activeExample}
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -6 }}
                        transition={{ duration: 0.35, ease: "easeInOut" }}
                        className="h-full flex flex-col"
                    >
                        <div className="bg-slate-900/70 rounded-xl p-5 sm:p-6 border border-violet-300/20 shadow-inner flex-grow">
                            <div className="flex items-start sm:items-center gap-4">
                                <div className="flex items-center justify-center w-12 h-12 text-violet-100 rounded-xl bg-gradient-to-br from-violet-500/35 to-indigo-500/25 p-2 border border-violet-300/30 shrink-0 shadow-md">
                                    {current.icon}
                                </div>
                                <div className="min-w-0">
                                    <span className="inline-block text-[11px] font-mono uppercase tracking-wider text-violet-300 px-2 py-0.5 rounded-md bg-violet-500/15 border border-violet-300/20 mb-1.5">
                                        {current.badge}
                                    </span>
                                    <h2 className="font-bold text-lg sm:text-xl md:text-2xl text-slate-50 leading-snug">
                                        {current.title}
                                    </h2>
                                </div>
                            </div>

                            <p className="mt-4 text-sm sm:text-base md:text-lg leading-relaxed text-slate-200">
                                {current.description}
                            </p>

                            <div className="mt-6">
                                <button
                                    type="button"
                                    className="bg-gradient-to-r from-violet-600 to-indigo-600 hover:from-violet-500 hover:to-indigo-500 text-white font-semibold py-2.5 px-5 md:py-3 md:px-6 rounded-xl transition-all duration-200 hover:-translate-y-0.5 shadow-[0_10px_28px_rgba(124,58,237,0.35)] border border-violet-300/25 flex items-center cursor-pointer"
                                    onClick={() => navigate(current.path)}
                                >
                                    <span className="flex items-center">
                                        Try This Query
                                        <ArrowForward
                                            className="ml-2"
                                            fontSize="small"
                                        />
                                    </span>
                                </button>
                            </div>
                        </div>
                    </motion.div>
                </AnimatePresence>
            </div>

            <div className="flex justify-between items-center mt-5 sm:mt-6 pt-2">
                <div className="flex space-x-2.5 sm:space-x-3">
                    {exampleData.map((item, index) => (
                        <button
                            key={item.id}
                            type="button"
                            onClick={() => handleDotClick(index)}
                            className={`h-2.5 rounded-full transition-all duration-300 cursor-pointer border-0 ${
                                index === activeExample
                                    ? "w-7 bg-violet-400 shadow-[0_0_10px_rgba(167,139,250,0.65)]"
                                    : "w-2.5 bg-slate-500/50 hover:bg-violet-300/70"
                            }`}
                            aria-label={`Example ${index + 1}: ${item.title}`}
                        />
                    ))}
                </div>

                <div className="flex space-x-2.5">
                    <button
                        type="button"
                        onClick={() => handleArrowClick("prev")}
                        className="w-9 h-9 rounded-full flex items-center justify-center bg-slate-900/75 hover:bg-violet-600/60 text-violet-100 transition-all duration-200 border border-violet-300/25 hover:border-violet-300/55 cursor-pointer"
                        aria-label="Previous example"
                    >
                        <ArrowBack fontSize="small" />
                    </button>
                    <button
                        type="button"
                        onClick={() => handleArrowClick("next")}
                        className="w-9 h-9 rounded-full flex items-center justify-center bg-slate-900/75 hover:bg-violet-600/60 text-violet-100 transition-all duration-200 border border-violet-300/25 hover:border-violet-300/55 cursor-pointer"
                        aria-label="Next example"
                    >
                        <ArrowForward fontSize="small" />
                    </button>
                </div>
            </div>
        </div>
    );
}
