/* eslint-disable react/prop-types */
import { Tooltip, Popover } from "antd";
import { Launch } from "@mui/icons-material";

const ATLAS_INFO = {
    DescartesHuman: {
        name: "Descartes Human",
        info: "A comprehensive single-cell atlas of human fetal development spanning 15 organs during midgestation, mapping both gene expression and chromatin accessibility across 4 million cells.",
        resourceEntry: "Brotman Baty Institute - descartes",
        resourceLink: "https://descartes.brotmanbaty.org/",
        journalEntry:
            "Science: A human cell atlas of fetal gene expression",
        journalLink: "https://www.science.org/doi/10.1126/science.aba7721",
        cells: "Fetal only (77 cell types)",
    },
    HumanCellLandscape: {
        name: "Human Cell Landscape",
        info: "The first broad reference map combining adult and fetal tissues to catalog human cell types across the lifespan, revealing key differences between stem cells and differentiated cells through single-cell gene expression analysis.",
        resourceEntry:
            "China National GeneBank Database - Human Cell Landscape",
        resourceLink: "https://db.cngb.org/HCL/",
        journalEntry:
            "Nature: Construction of a human cell landscape at single-cell level",
        journalLink: "https://www.nature.com/articles/s41586-020-2157-4",
        cells: "Fetal and adult (124 cell types)",
    },
    CellWeaver_scBaseCount: {
        name: "CellWeaver scBaseCount",
        info: "Whole-body human single-cell transcriptomic atlas resolving 1,226 organ × fine cell-type populations across 26.1 million cells from the Arc Institute scBaseCount harmonized corpus, expanding adult tissue and fine-lineage coverage.",
        resourceEntry: "Arc Institute — scBaseCount Corpus",
        resourceLink: "https://arcinstitute.org/tools/scbasecount",
        journalEntry:
            "Arc Institute: scBaseCount — Harmonized single-cell RNA-seq corpus",
        journalLink: "https://github.com/ArcInstitute/scBaseCount",
        cells: "1,226 organ × fine cell types (26.1M cells)",
    },
};

export default function CellAtlasSelectionInfo({
    atlasName,
    columnMode = false,
}) {
    if (!atlasName) {
        return <i className="text-gray-700">NA</i>;
    }

    const info = ATLAS_INFO[atlasName];
    if (!info) {
        return <span>{atlasName}</span>;
    }

    function popoverContent() {
        return (
            <>
                <p className="pl-3 p-1 mt-1 mb-2 rounded-lg bg-purple-100 text-purple-950">
                    <span className="font-semibold">Cell types:</span>{" "}
                    {info.cells}
                </p>
                <p>{info.info}</p>
                <p className="mt-1">
                    <span className="font-semibold">More information:</span>{" "}
                    <Tooltip
                        title={<i>{info.resourceEntry}</i>}
                        placement="bottom"
                    >
                        <a
                            href={info.resourceLink}
                            target="_blank"
                            rel="noopener noreferrer"
                        >
                            Resource Website
                            <sup className="text-xs">
                                <Launch fontSize="inherit" />
                            </sup>
                        </a>
                    </Tooltip>
                    {", "}
                    <Tooltip
                        title={<i>{info.journalEntry}</i>}
                        placement="bottom"
                    >
                        <a
                            href={info.journalLink}
                            target="_blank"
                            rel="noopener noreferrer"
                        >
                            Reference
                            <sup className="text-xs">
                                <Launch fontSize="inherit" />
                            </sup>
                        </a>
                    </Tooltip>
                </p>
            </>
        );
    }

    return (
        <Popover
            content={popoverContent}
            styles={{ root: { maxWidth: "420px" } }}
            placement="bottom"
        >
            {columnMode ? (
                info.name
            ) : (
                <div className="text-center font-medium">{info.name}</div>
            )}
        </Popover>
    );
}
