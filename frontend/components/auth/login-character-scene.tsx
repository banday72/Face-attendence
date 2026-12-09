"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef, type RefObject } from "react";
import * as THREE from "three";

import type { CursorGaze, LoginCharacterMood } from "./login-character.types";

const leftRestPosition = new THREE.Vector3(-0.43, -0.56, 0.2);
const rightRestPosition = new THREE.Vector3(0.43, -0.56, 0.2);
const leftCoverPosition = new THREE.Vector3(-0.25, 0.16, 0.76);
const rightCoverPosition = new THREE.Vector3(0.25, 0.16, 0.76);
const rightSlapPosition = new THREE.Vector3(0.25, 0.43, 0.76);
const rightArmScratch = new THREE.Vector3();

type CharacterModelProps = {
  gaze: RefObject<CursorGaze>;
  mood: LoginCharacterMood;
};

function CharacterModel({ gaze, mood }: CharacterModelProps) {
  const head = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const leftPupil = useRef<THREE.Group>(null);
  const rightPupil = useRef<THREE.Group>(null);
  const leftLid = useRef<THREE.Mesh>(null);
  const rightLid = useRef<THREE.Mesh>(null);
  const leftBrow = useRef<THREE.Mesh>(null);
  const rightBrow = useRef<THREE.Mesh>(null);
  const leftArm = useRef<THREE.Group>(null);
  const rightArm = useRef<THREE.Group>(null);
  const mouth = useRef<THREE.Mesh>(null);
  const blinkTime = useRef(0);
  const nextBlink = useRef(2.4 + Math.random() * 2.8);
  const previousMood = useRef<LoginCharacterMood>(mood);
  const nodStartedAt = useRef(-1);
  const angryStartedAt = useRef(-1);

  const smileGeometry = useMemo(() => {
    const shape = new THREE.Shape();
    shape.moveTo(-0.14, 0.025);
    shape.quadraticCurveTo(0, -0.12, 0.14, 0.025);
    shape.quadraticCurveTo(0, -0.045, -0.14, 0.025);
    return new THREE.ShapeGeometry(shape, 16);
  }, []);

  useFrame((state, delta) => {
    const cursor = gaze.current;
    const gazeX = cursor.active ? THREE.MathUtils.clamp(cursor.x, -1.25, 1.25) : 0;
    const gazeY = cursor.active ? THREE.MathUtils.clamp(cursor.y, -1.15, 1.15) : 0;
    const time = state.clock.elapsedTime;
    const happyBounce =
      mood === "happy" || mood === "celebrate"
        ? Math.abs(Math.sin(time * 8)) * (mood === "celebrate" ? 0.065 : 0.035)
        : 0;
    if (mood === "nod" && previousMood.current !== "nod") nodStartedAt.current = time;
    if (mood === "angry" && previousMood.current !== "angry") angryStartedAt.current = time;
    previousMood.current = mood;

    let nodAmount = 0;
    if (nodStartedAt.current >= 0) {
      const progress = THREE.MathUtils.clamp((time - nodStartedAt.current) / 0.48, 0, 1);
      nodAmount = Math.sin(progress * Math.PI) * 0.18;
      if (progress === 1) nodStartedAt.current = -1;
    }
    const angryProgress =
      mood === "angry" && angryStartedAt.current >= 0
        ? THREE.MathUtils.clamp((time - angryStartedAt.current) / 0.72, 0, 1)
        : 0;
    const impactElapsed = time - (angryStartedAt.current + 0.28);
    const slapRecoil =
      mood === "angry" && impactElapsed >= 0 ? Math.exp(-impactElapsed * 18) * 0.11 : 0;

    if (head.current) {
      head.current.rotation.y = THREE.MathUtils.damp(
        head.current.rotation.y,
        gazeX * 0.24,
        7,
        delta,
      );
      head.current.rotation.x = THREE.MathUtils.damp(
        head.current.rotation.x,
        -gazeY * 0.17 +
          (mood === "curious" ? 0.07 : 0) +
          nodAmount +
          slapRecoil,
        7,
        delta,
      );
      head.current.rotation.z = THREE.MathUtils.damp(
        head.current.rotation.z,
        mood === "curious" || mood === "concerned"
          ? -0.045
          : mood === "happy" || mood === "celebrate"
            ? 0.035
            : mood === "angry"
              ? 0.07
            : 0,
        6,
        delta,
      );
      head.current.position.y =
        0.47 +
        Math.sin(time * 1.5) * 0.014 +
        happyBounce -
        nodAmount * 0.035 -
        slapRecoil * 0.12;
    }

    for (const [pupil, homeX, homeY] of [
      [leftPupil.current, -0.27, 0.07],
      [rightPupil.current, 0.27, 0.07],
    ] as const) {
      if (!pupil) continue;
      pupil.position.x = THREE.MathUtils.damp(
        pupil.position.x,
        homeX + gazeX * 0.085,
        10,
        delta,
      );
      pupil.position.y = THREE.MathUtils.damp(
        pupil.position.y,
        homeY + gazeY * 0.075,
        10,
        delta,
      );
    }

    if (body.current) {
      body.current.position.y =
        -0.73 + Math.sin(time * 1.7) * 0.018 + happyBounce - slapRecoil * 0.08;
      body.current.scale.y = 1 + Math.sin(time * 1.7) * 0.008;
      body.current.rotation.x = THREE.MathUtils.damp(
        body.current.rotation.x,
        mood === "curious" ? 0.035 : mood === "concerned" ? -0.025 : mood === "angry" ? 0.045 : 0,
        6,
        delta,
      );
    }

    if (leftBrow.current) {
      leftBrow.current.position.y = THREE.MathUtils.damp(
        leftBrow.current.position.y,
        mood === "concerned" || mood === "angry" ? 0.28 : 0.31,
        7,
        delta,
      );
      leftBrow.current.rotation.z = THREE.MathUtils.damp(
        leftBrow.current.rotation.z,
        mood === "angry" ? -0.24 : 0.1,
        7,
        delta,
      );
    }
    if (rightBrow.current) {
      rightBrow.current.position.y = THREE.MathUtils.damp(
        rightBrow.current.position.y,
        mood === "concerned" || mood === "angry" ? 0.28 : 0.31,
        7,
        delta,
      );
      rightBrow.current.rotation.z = THREE.MathUtils.damp(
        rightBrow.current.rotation.z,
        mood === "angry" ? 0.24 : -0.1,
        7,
        delta,
      );
    }

    nextBlink.current -= delta;
    if (nextBlink.current <= 0 && blinkTime.current <= 0) {
      blinkTime.current = 0.18;
    }
    let blinkAmount = 0;
    if (blinkTime.current > 0) {
      const progress = 1 - blinkTime.current / 0.18;
      blinkAmount = progress < 0.5 ? progress * 2 : (1 - progress) * 2;
      blinkTime.current = Math.max(0, blinkTime.current - delta);
      if (blinkTime.current === 0) nextBlink.current = 2.2 + Math.random() * 3.2;
    }

    const lidHeight = mood === "cover" ? 0.18 : Math.max(0.001, blinkAmount * 0.18);
    if (leftLid.current) {
      leftLid.current.scale.y = THREE.MathUtils.damp(leftLid.current.scale.y, lidHeight, 22, delta);
    }
    if (rightLid.current) {
      rightLid.current.scale.y = THREE.MathUtils.damp(rightLid.current.scale.y, lidHeight, 22, delta);
    }

    const armEase = 1 - Math.exp(-delta * (mood === "angry" ? 18 : 7));
    const leftArmTarget = mood === "cover" ? leftCoverPosition : leftRestPosition;
    let rightArmTarget = mood === "cover" ? rightCoverPosition : rightRestPosition;
    if (mood === "angry") {
      if (angryProgress < 0.3) {
        const lift = angryProgress / 0.3;
        rightArmScratch.lerpVectors(
          rightRestPosition,
          rightSlapPosition,
          1 - Math.pow(1 - lift, 3),
        );
      } else if (angryProgress < 0.4) {
        rightArmScratch.copy(rightSlapPosition);
      } else if (angryProgress < 0.72) {
        const retreat = (angryProgress - 0.4) / 0.32;
        rightArmScratch.lerpVectors(
          rightSlapPosition,
          rightRestPosition,
          retreat * retreat * (3 - 2 * retreat),
        );
      } else {
        rightArmScratch.copy(rightRestPosition);
      }
      rightArmTarget = rightArmScratch;
    }
    if (leftArm.current) {
      leftArm.current.position.lerp(leftArmTarget, armEase);
      leftArm.current.rotation.z = THREE.MathUtils.damp(
        leftArm.current.rotation.z,
        mood === "cover" ? -0.12 : 0.28,
        8,
        delta,
      );
    }
    if (rightArm.current) {
      rightArm.current.position.lerp(rightArmTarget, armEase);
      rightArm.current.rotation.z = THREE.MathUtils.damp(
        rightArm.current.rotation.z,
        mood === "cover" ? 0.12 : -0.28,
        8,
        delta,
      );
    }

    if (mouth.current) {
      mouth.current.scale.x = THREE.MathUtils.damp(
        mouth.current.scale.x,
        mood === "happy" || mood === "nod" || mood === "celebrate"
          ? 1.24
          : mood === "concerned"
            ? 0.86
            : 1,
        7,
        delta,
      );
      mouth.current.scale.y = THREE.MathUtils.damp(
        mouth.current.scale.y,
        mood === "happy" || mood === "nod" || mood === "celebrate"
          ? 1.28
          : mood === "angry"
            ? -0.82
            : mood === "concerned"
              ? 0.9
              : 1,
        7,
        delta,
      );
    }
  });

  return (
    <group>
      <mesh position={[0, -1.49, -0.1]} rotation={[-Math.PI / 2, 0, 0]} scale={[1, 0.28, 1]}>
        <circleGeometry args={[0.78, 40]} />
        <meshBasicMaterial color="#100a18" transparent opacity={0.28} depthWrite={false} />
      </mesh>

      <group ref={body}>
        <mesh position={[0, -0.1, 0]} scale={[0.61, 0.55, 0.4]} castShadow receiveShadow>
          <sphereGeometry args={[1, 32, 24]} />
          <meshPhysicalMaterial color="#352044" roughness={0.34} clearcoat={0.55} />
        </mesh>
        <mesh position={[0, 0.22, 0.2]} scale={[0.46, 0.15, 0.2]}>
          <sphereGeometry args={[1, 28, 20]} />
          <meshPhysicalMaterial color="#ad8bd1" roughness={0.3} clearcoat={0.7} />
        </mesh>
        <mesh position={[0, -0.02, 0.397]}>
          <sphereGeometry args={[0.045, 16, 12]} />
          <meshStandardMaterial color="#ff837b" emissive="#a52d4a" emissiveIntensity={0.14} />
        </mesh>
        <mesh position={[0, -0.23, 0.396]}>
          <sphereGeometry args={[0.045, 16, 12]} />
          <meshStandardMaterial color="#ff837b" emissive="#a52d4a" emissiveIntensity={0.14} />
        </mesh>
      </group>

      <group ref={head} position={[0, 0.47, 0.06]}>
        <group position={[-0.43, 0.55, -0.03]} rotation={[0, 0, -0.14]}>
          <mesh castShadow>
            <coneGeometry args={[0.22, 0.58, 32]} />
            <meshPhysicalMaterial color="#d9c8ef" roughness={0.32} clearcoat={0.5} />
          </mesh>
          <mesh position={[0, -0.025, 0.14]} scale={[0.12, 0.2, 0.045]}>
            <sphereGeometry args={[1, 20, 16]} />
            <meshStandardMaterial color="#f19aa7" roughness={0.42} />
          </mesh>
        </group>
        <group position={[0.43, 0.55, -0.03]} rotation={[0, 0, 0.14]}>
          <mesh castShadow>
            <coneGeometry args={[0.22, 0.58, 32]} />
            <meshPhysicalMaterial color="#d9c8ef" roughness={0.32} clearcoat={0.5} />
          </mesh>
          <mesh position={[0, -0.025, 0.14]} scale={[0.12, 0.2, 0.045]}>
            <sphereGeometry args={[1, 20, 16]} />
            <meshStandardMaterial color="#f19aa7" roughness={0.42} />
          </mesh>
        </group>

        <mesh scale={[0.69, 0.7, 0.55]} castShadow receiveShadow>
          <sphereGeometry args={[1, 40, 32]} />
          <meshPhysicalMaterial
            color="#d9c8ef"
            roughness={0.28}
            metalness={0.02}
            clearcoat={0.65}
            clearcoatRoughness={0.22}
          />
        </mesh>

        <mesh position={[-0.27, 0.07, 0.49]} scale={[0.17, 0.19, 0.075]}>
          <sphereGeometry args={[1, 28, 22]} />
          <meshPhysicalMaterial color="#fffaff" roughness={0.16} clearcoat={0.9} />
        </mesh>
        <mesh position={[0.27, 0.07, 0.49]} scale={[0.17, 0.19, 0.075]}>
          <sphereGeometry args={[1, 28, 22]} />
          <meshPhysicalMaterial color="#fffaff" roughness={0.16} clearcoat={0.9} />
        </mesh>

        <group ref={leftPupil} position={[-0.27, 0.07, 0.55]}>
          <mesh scale={[0.083, 0.098, 0.045]}>
            <sphereGeometry args={[1, 24, 20]} />
            <meshPhysicalMaterial color="#9b62cc" roughness={0.2} clearcoat={1} />
          </mesh>
          <mesh position={[0.012, -0.004, 0.034]} scale={[0.044, 0.06, 0.025]}>
            <sphereGeometry args={[1, 20, 16]} />
            <meshStandardMaterial color="#21132d" roughness={0.18} />
          </mesh>
          <mesh position={[-0.018, 0.035, 0.055]}>
            <sphereGeometry args={[0.018, 14, 12]} />
            <meshBasicMaterial color="#ffffff" />
          </mesh>
        </group>
        <group ref={rightPupil} position={[0.27, 0.07, 0.55]}>
          <mesh scale={[0.083, 0.098, 0.045]}>
            <sphereGeometry args={[1, 24, 20]} />
            <meshPhysicalMaterial color="#9b62cc" roughness={0.2} clearcoat={1} />
          </mesh>
          <mesh position={[0.012, -0.004, 0.034]} scale={[0.044, 0.06, 0.025]}>
            <sphereGeometry args={[1, 20, 16]} />
            <meshStandardMaterial color="#21132d" roughness={0.18} />
          </mesh>
          <mesh position={[-0.018, 0.035, 0.055]}>
            <sphereGeometry args={[0.018, 14, 12]} />
            <meshBasicMaterial color="#ffffff" />
          </mesh>
        </group>

        <mesh ref={leftLid} position={[-0.27, 0.07, 0.63]} scale={[0.17, 0.001, 0.05]}>
          <sphereGeometry args={[1, 24, 18]} />
          <meshPhysicalMaterial color="#d9c8ef" roughness={0.3} />
        </mesh>
        <mesh ref={rightLid} position={[0.27, 0.07, 0.63]} scale={[0.17, 0.001, 0.05]}>
          <sphereGeometry args={[1, 24, 18]} />
          <meshPhysicalMaterial color="#d9c8ef" roughness={0.3} />
        </mesh>

        <mesh ref={leftBrow} position={[-0.27, 0.31, 0.5]} rotation={[0, 0, 0.1]} scale={[0.13, 0.028, 0.035]}>
          <sphereGeometry args={[1, 20, 14]} />
          <meshStandardMaterial color="#573d69" roughness={0.5} />
        </mesh>
        <mesh ref={rightBrow} position={[0.27, 0.31, 0.5]} rotation={[0, 0, -0.1]} scale={[0.13, 0.028, 0.035]}>
          <sphereGeometry args={[1, 20, 14]} />
          <meshStandardMaterial color="#573d69" roughness={0.5} />
        </mesh>

        <mesh position={[-0.41, -0.14, 0.45]} scale={[0.085, 0.045, 0.025]}>
          <sphereGeometry args={[1, 18, 14]} />
          <meshBasicMaterial color="#f38a9a" transparent opacity={0.72} />
        </mesh>
        <mesh position={[0.41, -0.14, 0.45]} scale={[0.085, 0.045, 0.025]}>
          <sphereGeometry args={[1, 18, 14]} />
          <meshBasicMaterial color="#f38a9a" transparent opacity={0.72} />
        </mesh>
        <mesh position={[0, -0.15, 0.56]} scale={[0.075, 0.055, 0.055]}>
          <sphereGeometry args={[1, 22, 16]} />
          <meshPhysicalMaterial color="#f1848f" roughness={0.24} clearcoat={0.7} />
        </mesh>
        <mesh ref={mouth} geometry={smileGeometry} position={[0, -0.25, 0.555]}>
          <meshBasicMaterial color="#51354f" side={THREE.DoubleSide} />
        </mesh>
      </group>

      <group ref={leftArm} position={[-0.43, -0.56, 0.2]} rotation={[0, 0, 0.28]}>
        <mesh position={[0, 0.12, 0]} castShadow>
          <capsuleGeometry args={[0.105, 0.29, 6, 12]} />
          <meshPhysicalMaterial color="#8f6aae" roughness={0.34} clearcoat={0.45} />
        </mesh>
        <mesh position={[0, 0.34, 0.08]} scale={[0.13, 0.14, 0.12]} castShadow>
          <sphereGeometry args={[1, 24, 20]} />
          <meshPhysicalMaterial color="#d9c8ef" roughness={0.32} clearcoat={0.5} />
        </mesh>
      </group>
      <group ref={rightArm} position={[0.43, -0.56, 0.2]} rotation={[0, 0, -0.28]}>
        <mesh position={[0, 0.12, 0]} castShadow>
          <capsuleGeometry args={[0.105, 0.29, 6, 12]} />
          <meshPhysicalMaterial color="#8f6aae" roughness={0.34} clearcoat={0.45} />
        </mesh>
        <mesh position={[0, 0.34, 0.08]} scale={[0.13, 0.14, 0.12]} castShadow>
          <sphereGeometry args={[1, 24, 20]} />
          <meshPhysicalMaterial color="#d9c8ef" roughness={0.32} clearcoat={0.5} />
        </mesh>
      </group>
    </group>
  );
}

type LoginCharacterSceneProps = {
  gaze: RefObject<CursorGaze>;
  mood: LoginCharacterMood;
  visible: boolean;
};

export default function LoginCharacterScene({
  gaze,
  mood,
  visible,
}: LoginCharacterSceneProps) {
  return (
    <Canvas
      aria-hidden="true"
      shadows
      dpr={[1, 1.5]}
      frameloop={visible ? "always" : "never"}
      camera={{ position: [0, 0, 5.5], fov: 35 }}
      gl={{ alpha: true, antialias: true, powerPreference: "low-power" }}
    >
      <ambientLight intensity={1.25} />
      <directionalLight
        position={[3, 4, 5]}
        intensity={2.2}
        color="#fff1df"
        castShadow
        shadow-mapSize-width={512}
        shadow-mapSize-height={512}
        shadow-bias={-0.0002}
      />
      <pointLight position={[-2, 1, 2]} intensity={7} color="#cba3ff" distance={7} />
      <pointLight position={[2, -1, 2]} intensity={3} color="#ff827e" distance={5} />
      <CharacterModel gaze={gaze} mood={mood} />
    </Canvas>
  );
}
