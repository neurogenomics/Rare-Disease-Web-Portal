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
                <span className="text-purple-300 font-medium">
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
                <span className="text-purple-300 font-medium">microglia</span>{" "}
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
                <span className="text-purple-300 font-medium">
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
                <span className="text-purple-300 font-medium">
                    always associated with intellectual disability
                </span>{" "}
                but{" "}
                <span className="text-purple-300 font-medium">
                    rarely cause death
                </span>
                . Additionally, only show phenotypes{" "}
                <span className="text-purple-300 font-medium">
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
                <span className="text-purple-300 font-medium">
                    seizure genes with ClinVar P/LP pLoF variants
                </span>{" "}
                highly expressed in{" "}
                <span className="text-purple-300 font-medium">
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
                <span className="text-purple-300 font-medium">
                    unseen post-freeze disease genes &amp; VUS proxies
                </span>{" "}
                (temporal HPO hold-out, GenCC dose-response with built-in
                negative control) and{" "}
                <span className="text-purple-300 font-medium">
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
        <div className="backdrop-blur-sm bg-black/30 p-5 sm:p-8 rounded-xl shadow-2xl border border-purple-400/20 flex flex-col w-full">
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-5 sm:mb-7">
                <div className="text-2xl lg:text-4xl font-semibold leading-tight bg-clip-text text-transparent bg-gradient-to-r from-purple-300 to-indigo-300">
                    Examples
                </div>
                <span className="text-xs sm:text-sm text-purple-200/80 font-mono">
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
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        exit={{ opacity: 0 }}
                        transition={{ duration: 0.45, ease: "easeInOut" }}
                        className="h-full flex flex-col"
                    >
                        <div className="bg-purple-900/30 rounded-xl p-5 sm:p-6 border border-purple-400/20 flex-grow">
                            <div className="flex items-start sm:items-center gap-4">
                                <div className="flex items-center justify-center w-11 h-11 sm:w-12 sm:h-12 text-purple-100 rounded-full bg-purple-800/50 p-2 border border-purple-400/25 shrink-0">
                                    {current.icon}
                                </div>
                                <div className="min-w-0">
                                    <span className="inline-block text-xs font-mono uppercase tracking-wider text-purple-300 mb-1">
                                        {current.badge}
                                    </span>
                                    <h2 className="font-bold text-lg sm:text-xl md:text-2xl text-purple-50 leading-snug">
                                        {current.title}
                                    </h2>
                                </div>
                            </div>

                            <p className="mt-4 text-sm sm:text-base md:text-lg leading-relaxed text-purple-50">
                                {current.description}
                            </p>

                            <div className="mt-6">
                                <button
                                    type="button"
                                    className="bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white font-bold py-2.5 px-5 md:py-3 md:px-6 rounded-lg transition-all duration-200 transform hover:scale-105 shadow-lg flex items-center"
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
                            className={`h-2.5 rounded-full transition-all duration-300 ${
                                index === activeExample
                                    ? "w-6 bg-purple-300"
                                    : "w-2.5 bg-purple-200/40 hover:bg-purple-200/70"
                            }`}
                            aria-label={`Example ${index + 1}: ${item.title}`}
                        />
                    ))}
                </div>

                <div className="flex space-x-3">
                    <button
                        type="button"
                        onClick={() => handleArrowClick("prev")}
                        className="w-9 h-9 rounded-full flex items-center justify-center bg-purple-800/40 hover:bg-purple-800/70 text-purple-100 transition-all duration-200 border border-purple-400/20"
                        aria-label="Previous example"
                    >
                        <ArrowBack fontSize="small" />
                    </button>
                    <button
                        type="button"
                        onClick={() => handleArrowClick("next")}
                        className="w-9 h-9 rounded-full flex items-center justify-center bg-purple-800/40 hover:bg-purple-800/70 text-purple-100 transition-all duration-200 border border-purple-400/20"
                        aria-label="Next example"
                    >
                        <ArrowForward fontSize="small" />
                    </button>
                </div>
            </div>
        </div>
    );
}
