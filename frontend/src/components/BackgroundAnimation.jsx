/* eslint-disable react/no-unknown-property, react/prop-types */
import { useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { Color } from "three";
import { DnaModel } from "./DnaModel";
import { useSpring, animated } from "@react-spring/three";

const MIN_RADIUS = 7.5;
const MAX_RADIUS = 15;
const DEPTH = 2;
const LEFT_COLOR = "6366f1";
const RIGHT_COLOR = "8b5cf6";
const NUM_POINTS = 2500;

/**
 * --- Credit ---
 * https://stackoverflow.com/questions/16360533/calculate-color-hex-having-2-colors-and-percent-position
 */
const getGradientStop = (ratio) => {
    // For outer ring numbers potentially past max radius,
    // just clamp to 0
    ratio = ratio > 1 ? 1 : ratio < 0 ? 0 : ratio;

    const c0 = LEFT_COLOR.match(/.{1,2}/g).map(
        (oct) => parseInt(oct, 16) * (1 - ratio)
    );
    const c1 = RIGHT_COLOR.match(/.{1,2}/g).map(
        (oct) => parseInt(oct, 16) * ratio
    );
    const ci = [0, 1, 2].map((i) => Math.min(Math.round(c0[i] + c1[i]), 255));
    const color = ci
        .reduce((a, v) => (a << 8) + v, 0)
        .toString(16)
        .padStart(6, "0");

    return `#${color}`;
};

const calculateColor = (x) => {
    const maxDiff = MAX_RADIUS * 2;
    const distance = x + MAX_RADIUS;

    const ratio = distance / maxDiff;

    const stop = getGradientStop(ratio);
    return stop;
};

const randomFromInterval = (min, max) => {
    return Math.random() * (max - min) + min;
};

const pointsInner = Array.from({ length: NUM_POINTS }, (v, k) => k + 1).map(
    (num) => {
        const randomRadius = randomFromInterval(MIN_RADIUS, MAX_RADIUS);
        const randomAngle = Math.random() * Math.PI * 2;

        const x = Math.cos(randomAngle) * randomRadius;
        const y = Math.sin(randomAngle) * randomRadius;
        const z = randomFromInterval(-DEPTH, DEPTH);

        const color = calculateColor(x);

        return {
            idx: num,
            position: [x, y, z],
            color,
        };
    }
);

const pointsOuter = Array.from({ length: NUM_POINTS / 4 }, (v, k) => k + 1).map(
    (num) => {
        const randomRadius = randomFromInterval(MIN_RADIUS / 2, MAX_RADIUS * 2);
        const angle = Math.random() * Math.PI * 2;

        const x = Math.cos(angle) * randomRadius;
        const y = Math.sin(angle) * randomRadius;
        const z = randomFromInterval(-DEPTH * 10, DEPTH * 10);

        const color = calculateColor(x);

        return {
            idx: num,
            position: [x, y, z],
            color,
        };
    }
);

function BackgroundAnimation({ homePage = false}) {
    const positions = {
        camera: homePage ? [-4, -4, 30] : [-6, -6, 20],
        mesh: homePage ? [8, 1, 0] : [0, 0, 0],
        light: homePage ? [-30, 20, 0] : [-30, 0, -30],
    };

    return (
        <>
            <Canvas
                camera={{
                    position: positions.camera,
                }}
                dpr={[1, 1.5]}
                className="bg-slate-900"
            >
                <mesh position={positions.mesh}>
                <OrbitControls
                    maxDistance={20}
                    minDistance={10}
                    enableZoom={false}
                />
                <ambientLight intensity={1.1}/>
                <directionalLight position={[10, 12, 20]} intensity={3} color="#e9daff"/>
                <directionalLight position={positions.light} intensity={2.2} color="#7bdcff"/>
                <pointLight position={positions.light} power={10.0} />
                <PointCircle />
                <AnimatedDnaModel scale={homePage ? 0.435 : 0.4225} />
                </mesh>
            </Canvas>
        </>
    );
}

function AnimatedDnaModel({ scale: target }) {
    // Grow the model once, without scaling the child mesh a second time.
    const { scale } = useSpring({
        from: { scale: target - 0.03 },
        to: { scale: target },
        immediate: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
        config: { duration: 5000 },
    });

    return (
        <animated.group scale={scale}>
            <DnaModel />
        </animated.group>
    );
}

const stars = [...pointsInner, ...pointsOuter];
const positions = new Float32Array(stars.flatMap(p => p.position));
const colors = new Float32Array(stars.flatMap(p => new Color(p.color).toArray()));

function PointCircle() {
    const ref = useRef(null);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    useFrame(({ clock }) => {
        if (!reduced && ref.current) ref.current.rotation.z = clock.getElapsedTime() * 0.022;
    });
    return (
        <points ref={ref}>
            <bufferGeometry>
                <bufferAttribute attach="attributes-position" args={[positions, 3]} />
                <bufferAttribute attach="attributes-color" args={[colors, 3]} />
            </bufferGeometry>
            <pointsMaterial vertexColors size={0.095} transparent opacity={0.78} depthWrite={false} />
        </points>
    );
}

export default BackgroundAnimation;
