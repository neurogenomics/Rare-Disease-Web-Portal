import { Link } from "react-router-dom";
import AtlasSummary from "../components/AtlasSummary";
import { portalFetch, USE_PORTAL_SNAPSHOTS } from "../lib/portalAPI.js";
import ExplorerSidebar from "../components/ExplorerSidebar";
import { CW, phenotypeHref } from "../lib/atlasComparison";
import SnapshotScopeNotice from "../components/SnapshotScopeNotice.jsx";
import EvidenceEntry from "../components/EvidenceEntry.jsx";
import { useEffect, useRef, useState } from "react";
import {
    Layout,
    Tabs,
    theme,
    Descriptions,
    Collapse,
    InputNumber,
    Alert,
} from "antd";
import PhenotypeTree from "../components/PhenotypeTree.jsx";
import PhenotypeTableDisease from "../components/PhenotypeTableDisease.jsx";
import PhenotypeTableDisease1 from "../components/PhenotypeTableDisease1.jsx";
import PhenotypeTableDisease2 from "../components/PhenotypeTableDisease2.jsx";
import { BASE_API_URL, ONTOLOGY_API_URL } from "../../config.js";
import CustomHeader from "../components/utilities/Header.jsx";
import CustomFooter from "../components/utilities/Footer.jsx";
import NotFound from "../components/utilities/Texts.jsx";
import { SettingsOutlined } from "@mui/icons-material";
import SeverityTierHover from "../components/info/SeverityTierHover.jsx";
import SeverityTierInfo from "../components/info/SeverityTierInfo.jsx";
import SeverityScoreInfo from "../components/info/SeverityScoreInfo.jsx";
import SeverityScoreHover from "../components/info/SeverityScoreHover.jsx";
import LinkHPOID from "../components/link/LinkHPOID.jsx";
import PageIntro from "../components/PageIntro.jsx";
import { urlParser, urlSetter } from "../scripts/urlHandlers.js";
import ShareButton from "../components/utilities/ShareButton.jsx";

const { Content } = Layout;

export default function PhenotypePage() {
    // URL Parsing
    const { jump, url_db_type } = urlParser("phenotype");

    const {
        token: { colorBgContainer, borderRadiusLG },
    } = theme.useToken();

    const data = jump;
    const [dataRef, setDataRef] = useState(null);
    const [sourceError, setSourceError] = useState(null);
    const size = url_db_type || CW;

    const [desItem, setDesItem] = useState([]);
    const [decimalPoints, setDecimalPoints] = useState(3);

    useEffect(() => {
        document.title = "Phenotypes · Rare Disease Celltyping Portal";
    }, []);

    // Tour
    const tourRefAtlas = useRef(null);
    const tourRefSearch = useRef(null);
    const tourRefSelect = useRef(null);

    const tourSteps = [
        {
            key: "atlas-search",
            target: () => tourRefAtlas.current,
        },
        {
            key: "phenotype-search",
            target: () => tourRefSearch.current,
        },
        {
            key: "phenotype-select",
            target: () => tourRefSelect.current,
        },
    ];

    const selectAtlas = (atlas) => {
        if (atlas !== size) urlSetter({ jump: data, db_type: atlas });
    };
    const handleSizeChange = e => selectAtlas(e.target.value);

    const handleDecimalChange = (decimalPoints) => {
        setDecimalPoints(decimalPoints);
    };

    const fetchData = async (key) => {
        let itemsTemp = [];
        itemsTemp.push({
            label: "Phenotype ID",
            key: "hpo-id",
            children: <LinkHPOID hpoId={key} />,
        });

        const result = await portalFetch(
            `${ONTOLOGY_API_URL}/api/hp/terms/${key}`
        ).then((res) => {
            if (!res.ok) throw new Error("Phenotype definition source unavailable");
            return res.json();
        });

        itemsTemp.push({
            label: "Definition",
            key: "definition",
            children: result.definition || (USE_PORTAL_SNAPSHOTS ? "Not included in this snapshot" : <NotFound />),
        });
        itemsTemp.push({
            label: "Synonyms",
            key: "synonyms",
            children: result.synonyms?.join(" - ") || <NotFound />,
        });
        itemsTemp.push({
            label: "Comment",
            key: "comment",
            children: result.comment || (USE_PORTAL_SNAPSHOTS ? "Not included in this snapshot" : <NotFound />),
        });
        itemsTemp.push({
            label: "Cross References",
            key: "cross-references",
            children: result.xrefs?.join(", ") || (USE_PORTAL_SNAPSHOTS ? "Not included in this snapshot" : <NotFound />),
        });

        try {
            const result1 = await portalFetch(
                `${BASE_API_URL}/api/hpo-definitionNew/${key}`
            ).then((res) => {
                if (!res.ok) throw new Error("Severity source unavailable");
                return res.json();
            });
            if (!result1[0]) throw new Error("Severity annotation not present in this source");
            itemsTemp.push({
                label: (
                    <>
                        Severity Score <SeverityScoreInfo />
                    </>
                ),
                key: "5",
                children: (
                    <SeverityScoreHover
                        score={result1[0].severity_score_gpt}
                        decimalPoints={decimalPoints}
                        showPercentile={true}
                    />
                ) || <NotFound />,
            });
            itemsTemp.push({
                label: (
                    <>
                        Severity Class <SeverityTierInfo />
                    </>
                ),
                key: "6",
                children: (
                    <SeverityTierHover tier={result1[0].severity_class} />
                ) || <NotFound />,
            });
        } catch (e) {
            setSourceError("The severity source has no usable annotation for this phenotype. Severity remains unknown.");
        }

        return { itemsTemp, result };
    };

    const getData = id => urlSetter({ jump: id, db_type: size });

    const onload = async (data) => {
        setSourceError(null);
        try {
            const { itemsTemp, result } = await fetchData(data);
            setDataRef(result.name);
            document.title = result.name + " · Rare Disease Celltyping Portal";
            setDesItem(itemsTemp);
        } catch {
            setDataRef(data);
            setDesItem([]);
            setSourceError("The phenotype definition source could not be loaded. Follow the evidence snapshots or retry this selection.");
        }
        return false;
    };

    useEffect(() => {
        if (jump) {
            onload(jump);
        }
        // The router remounts this explorer when the URL changes; selection stays explicit.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // Advanced Settings
    const genExtra = () => <SettingsOutlined />; // Settings icon
    const advancedSettingsChildren = [
        <InputNumber
            key="decimal-points"
            min={1}
            max={10}
            defaultValue={decimalPoints}
            addonBefore={"Decimal Points"}
            style={{ width: "100%" }}
            onChange={handleDecimalChange}
            onKeyDown={(e) => {
                if (e.key === "Enter") {
                    e.preventDefault(); // Prevent the default behavior of the Enter key
                }
            }}
        />,
    ];
    const advancedSettingsMain = [
        {
            key: "1",
            title: "Advanced Settings",
            label: <p className="font-semibold">Advanced Settings</p>,
            children: advancedSettingsChildren,
            extra: genExtra(),
        },
    ];

    return (
        <>
            <CustomHeader activePageKey="phenotype" />
            <Layout className="portal-page portal-explorer">
                <ExplorerSidebar atlas={size} atlasRef={tourRefAtlas} onChange={handleSizeChange}>
                    <PhenotypeTree
                        onGetData={getData}
                        dbType={size}
                        tourRefs={[tourRefSearch, tourRefSelect]}
                    />
                    <Collapse
                        items={advancedSettingsMain}
                        size="small"
                        style={{ background: colorBgContainer }}
                    />
                </ExplorerSidebar>
                <Layout className="portal-content-layout">
                    <Content className="portal-content">
                        {data ? (
                            <div
                                className="portal-results"
                                style={{
                                    padding: 24,
                                    minHeight: 560,
                                    background: colorBgContainer,
                                    borderRadius: borderRadiusLG,
                                }}
                            >
                                <div className="portal-panel-heading">
                                    <div><Link to="/phenotype">Phenotypes</Link> · {data}
                                        <h1>{dataRef || data}</h1>
                                    </div>
                                    <ShareButton />
                                </div>
                                <details className="ac-check">
                                  <summary>Definition, synonyms and severity</summary>
                                  {sourceError && <Alert type="warning" showIcon message={sourceError} />}
                                  <Descriptions
                                    column={1}
                                    size={"small"}
                                    labelStyle={{
                                        color: "#262626",
                                        width: "200px",
                                    }}
                                    style={{
                                        margin: "16px 0",
                                    }}
                                    bordered
                                    items={desItem}
                                  />
                                </details>

                                <Tabs type="card" items={[
                                    { key: "cells", label: "Cell Associations", children: (
                                        <AtlasSummary id={data} atlas={size} select={selectAtlas}>
                                            <PhenotypeTableDisease2 hpid={data} hpname={dataRef} dbType={size} decimalPoints={decimalPoints} />
                                        </AtlasSummary>
                                    ) },
                                    { key: "diseases", label: "Disease Associations", children: <PhenotypeTableDisease hpid={data} /> },
                                    { key: "genes", label: "Gene Associations", children: <PhenotypeTableDisease1 hpid={data} /> },
                                ]} />
                            </div>
                        ) : (
                            <div className="portal-results bg-white p-6 rounded-lg">
                                <h1>Phenotypes</h1>
                                <p>Select a phenotype to explore enriched cells, diseases and genes.</p>
                                <div className="explorer-examples">
                                    <Link to={phenotypeHref('HP:0001638', size)}>Cardiomyopathy</Link>
                                    <Link to={phenotypeHref('HP:0000556', size)}>Retinal dystrophy</Link>
                                    <Link to={phenotypeHref('HP:0005110', size)}>Atrial fibrillation</Link>
                                </div>
                                <details className="ac-check"><summary>How to explore phenotypes</summary>
                                <PageIntro description="Select a phenotype to see enriched cells, associated diseases and genes." tourSteps={tourSteps} />
                                </details>
                                <AtlasSummary />
                            </div>
                        )}
                        {data && <EvidenceEntry />}
                        <SnapshotScopeNotice />
                    </Content>
                    <CustomFooter />
                </Layout>
            </Layout>
        </>
    );
}
