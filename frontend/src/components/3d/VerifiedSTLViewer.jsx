import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js';
import { Box, Camera, Maximize2, RotateCcw } from 'lucide-react';

function STLMeshLayer({ url, color, visible, opacity, wireframe, onSelect, name, selected }) {
  const [geometry, setGeometry] = useState(null);

  useEffect(() => {
    let active = true;
    if (!url) {
      setGeometry(null);
      return;
    }
    const loader = new STLLoader();
    loader.load(
      url,
      (geom) => {
        if (!active) {
          geom.dispose();
          return;
        }
        geom.computeVertexNormals();
        setGeometry(geom);
      },
      undefined,
      () => {
        if (active) setGeometry(null);
      }
    );
    return () => {
      active = false;
    };
  }, [url]);

  useEffect(() => {
    return () => {
      if (geometry) geometry.dispose();
    };
  }, [geometry]);

  if (!visible || !geometry) return null;

  return (
    <mesh
      geometry={geometry}
      onClick={(e) => {
        e.stopPropagation();
        onSelect?.(name);
      }}
    >
      <meshStandardMaterial
        color={selected ? '#FBBF24' : color}
        roughness={0.42}
        metalness={0.08}
        wireframe={wireframe}
        transparent={opacity < 1}
        opacity={opacity}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}

function FittedAssembly({ children, versionKey }) {
  const groupRef = useRef(null);
  const { camera } = useThree();
  const [transform, setTransform] = useState({ pos: [0, 0, 0], scale: 1 });

  useEffect(() => {
    if (!groupRef.current) return;
    const id = setTimeout(() => {
      if (!groupRef.current) return;
      const box = new THREE.Box3().setFromObject(groupRef.current);
      if (box.isEmpty()) return;
      const center = new THREE.Vector3();
      const size = new THREE.Vector3();
      box.getCenter(center);
      box.getSize(size);
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      const s = 5.2 / maxDim;
      setTransform({
        pos: [-center.x * s, -center.y * s + 0.3, -center.z * s],
        scale: s,
      });
      camera.position.set(5.6, 3.8, 6.2);
      camera.lookAt(0, 0.3, 0);
    }, 150);
    return () => clearTimeout(id);
  }, [versionKey, camera]);

  return (
    <group ref={groupRef} position={transform.pos} scale={transform.scale} rotation={[-Math.PI / 2, 0, 0]}>
      {children}
    </group>
  );
}

export default function VerifiedSTLViewer({
  structures = [],
  variant = 'lcc',
  visibility = {},
  opacity = 1.0,
  wireframe = false,
  selectedStructure = null,
  onSelectStructure,
}) {
  const containerRef = useRef(null);
  const [resetSeed, setResetSeed] = useState(0);

  const activeUrlsKey = useMemo(
    () =>
      structures
        .map((s) => `${s.slug}:${variant === 'raw' ? s.raw_stl_url : s.lcc_stl_url}`)
        .join('|'),
    [structures, variant]
  );

  const handleFullscreen = () => {
    if (!containerRef.current) return;
    if (document.fullscreenElement) document.exitFullscreen();
    else containerRef.current.requestFullscreen();
  };

  const handleScreenshot = () => {
    const canvas = containerRef.current?.querySelector('canvas');
    if (!canvas) return;
    const link = document.createElement('a');
    link.download = `kneeaxis-3d-stl-${Date.now()}.png`;
    link.href = canvas.toDataURL('image/png');
    link.click();
  };

  return (
    <div
      ref={containerRef}
      className="relative w-full h-[540px] rounded-xl overflow-hidden bg-gradient-to-b from-slate-900 via-slate-950 to-slate-900 border border-slate-800 shadow-xl select-none"
    >
      <Canvas
        camera={{ position: [5.6, 3.8, 6.2], fov: 42 }}
        gl={{ preserveDrawingBuffer: true, antialias: true }}
      >
        <ambientLight intensity={0.75} />
        <directionalLight position={[10, 14, 10]} intensity={1.15} />
        <directionalLight position={[-10, -8, -8]} intensity={0.45} />
        <directionalLight position={[0, 2, -10]} intensity={0.45} />

        <Suspense fallback={null}>
          <FittedAssembly key={resetSeed} versionKey={activeUrlsKey}>
            {structures.map((s) => (
              <STLMeshLayer
                key={`${s.slug}-${variant}`}
                name={s.name}
                url={variant === 'raw' ? s.raw_stl_url : s.lcc_stl_url}
                color={s.color}
                visible={visibility[s.slug] ?? true}
                opacity={opacity}
                wireframe={wireframe}
                selected={selectedStructure === s.name}
                onSelect={onSelectStructure}
              />
            ))}
          </FittedAssembly>
          <gridHelper args={[14, 28, '#1e293b', '#0f172a']} position={[0, -3.2, 0]} />
        </Suspense>

        <OrbitControls enableDamping dampingFactor={0.05} minDistance={2.2} maxDistance={18} target={[0, 0.3, 0]} />
      </Canvas>

      <div className="absolute top-3 left-3 flex items-center gap-2 rounded-lg bg-slate-900/85 px-3 py-1.5 backdrop-blur-md border border-slate-700/60 text-xs text-slate-200">
        <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
        <span className="font-semibold">Real 3D nnU-Net v2 STL ({variant === 'raw' ? 'Raw Conservative' : 'Explicit LCC-Cleaned'})</span>
      </div>

      <div className="absolute top-3 right-3 flex items-center gap-1.5 rounded-lg bg-slate-900/80 p-1.5 backdrop-blur-md border border-slate-700/60 shadow-lg">
        <button
          onClick={handleScreenshot}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white transition-colors cursor-pointer"
          title="Capture Snapshot"
        >
          <Camera className="h-4 w-4" />
        </button>
        <button
          onClick={() => setResetSeed((n) => n + 1)}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white transition-colors cursor-pointer"
          title="Reset Camera"
        >
          <RotateCcw className="h-4 w-4" />
        </button>
        <button
          onClick={handleFullscreen}
          className="rounded p-1.5 text-slate-300 hover:bg-slate-800 hover:text-white transition-colors cursor-pointer"
          title="Toggle Fullscreen"
        >
          <Maximize2 className="h-4 w-4" />
        </button>
      </div>

      <div className="absolute bottom-3 left-3 flex items-center gap-2 rounded-lg bg-slate-900/85 px-3 py-1.5 backdrop-blur-md border border-slate-700/60 text-xs text-slate-300">
        <Box className="h-3.5 w-3.5 text-blue-400" />
        <span>Selected:</span>
        <span className="font-semibold text-blue-400">
          {selectedStructure || 'None (Click any anatomical STL)'}
        </span>
      </div>

      <div className="absolute bottom-3 right-3 text-[11px] text-slate-400 font-mono hidden sm:block">
        Native NIfTI Physical Space (mm) • Three.js STLLoader
      </div>
    </div>
  );
}
