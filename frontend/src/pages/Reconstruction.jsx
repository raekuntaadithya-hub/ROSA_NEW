import AppLayout from '@/layouts/AppLayout';
import KneeViewer from '@/components/3d/KneeViewer';
import VerifiedSTLViewer from '@/components/3d/VerifiedSTLViewer';
import { mockPatients } from '@/data/mockPatients';
import { mockReconstructions, mockMeasurements } from '@/data/mockData';
import verifiedNnUNetData from '@/data/verifiedNnUNetData.json';
import { usePatientStore, useViewerStore } from '@/store/useAppStore';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'wouter';
import {
  Box,
  Eye,
  EyeOff,
  Sliders,
  Sparkles,
  Download,
  ArrowRight,
  Activity,
  Compass,
} from 'lucide-react';
import { toast } from 'sonner';

export default function Reconstruction() {
  const { selectedPatientId, setSelectedPatient } = usePatientStore();
  const currentPatientId = selectedPatientId || 'PT-001';
  const patient = mockPatients.find((p) => p.id === currentPatientId) || mockPatients[0];
  const reconData = mockReconstructions[currentPatientId] || mockReconstructions['PT-001'];
  const measurements = mockMeasurements[currentPatientId] || mockMeasurements['PT-001'];

  const {
    showFemur,
    showTibia,
    showPatella,
    opacity,
    wireframe,
    showMechanicalAxis,
    showTEA,
    showJointLine,
    selectedBone,
    setShowFemur,
    setShowTibia,
    setShowPatella,
    setOpacity,
    setWireframe,
    setShowMechanicalAxis,
    setShowTEA,
    setShowJointLine,
    setSelectedBone,
  } = useViewerStore();

  const [viewerMode, setViewerMode] = useState('verified'); // 'verified' | 'legacy'
  const [cohortData, setCohortData] = useState(verifiedNnUNetData?.cohort || { cases: [] });
  const [verifiedCaseId, setVerifiedCaseId] = useState('oaizib_407');
  const [meshVariant, setMeshVariant] = useState('lcc'); // 'lcc' | 'raw'
  const [verifiedVisibility, setVerifiedVisibility] = useState({
    femur: true,
    femoral_cartilage: true,
    tibia: true,
    medial_tibial_cartilage: true,
    lateral_tibial_cartilage: true,
  });
  const [selectedVerifiedStruct, setSelectedVerifiedStruct] = useState(null);

  useEffect(() => {
    fetch('/api/v1/mesh/oaizib/cases')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.cases?.length) setCohortData(d);
      })
      .catch(() => {});
  }, []);

  const verifiedCase = useMemo(
    () => cohortData?.cases?.find((c) => c.case_id === verifiedCaseId) || cohortData?.cases?.[0],
    [cohortData, verifiedCaseId]
  );

  const selectedVerifiedData = useMemo(
    () => verifiedCase?.structures?.find((s) => s.name === selectedVerifiedStruct) || verifiedCase?.structures?.[0],
    [verifiedCase, selectedVerifiedStruct]
  );

  const handleExportMesh = (format) => {
    if (viewerMode === 'verified' && selectedVerifiedData) {
      const url = meshVariant === 'raw' ? selectedVerifiedData.raw_stl_url : selectedVerifiedData.lcc_stl_url;
      if (url) {
        const a = document.createElement('a');
        a.href = url;
        a.download = `${verifiedCase.case_id}_${selectedVerifiedData.slug}_${meshVariant}.stl`;
        a.click();
        toast.success(`Downloading Verified STL (${selectedVerifiedData.name})`, {
          description: `${verifiedCase.case_id} (${meshVariant.toUpperCase()}) in physical MRI mm space.`,
        });
        return;
      }
    }
    toast.success(`Exporting 3D Mesh (${format})`, {
      description: `Patient ${patient.name} (${patient.id}) knee model exported with anatomical landmarks.`,
    });
  };

  const selectedBoneData = reconData?.bones.find((b) => b.boneType === selectedBone);

  return (
    <AppLayout>
      <div className="space-y-6">
        {/* Top Header */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">3D Knee Reconstruction</h1>
              <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700 border border-blue-200">
                <Sparkles className="h-3 w-3" />
                Surface Extraction: High-Res
              </span>
            </div>
            <p className="text-sm text-slate-500">
              Interactive 3D anatomical surface model generated from AI segmentation for ROSA planning
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs font-semibold">
              <button
                onClick={() => setViewerMode('verified')}
                className={`rounded-md px-3 py-1.5 transition-colors cursor-pointer ${
                  viewerMode === 'verified' ? 'bg-blue-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Verified 3D nnU-Net v2 (OAIZIB-CM)
              </button>
              <button
                onClick={() => setViewerMode('legacy')}
                className={`rounded-md px-3 py-1.5 transition-colors cursor-pointer ${
                  viewerMode === 'legacy' ? 'bg-slate-800 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Surgical Planning Demo
              </button>
            </div>

            {viewerMode === 'verified' ? (
              <select
                value={verifiedCaseId}
                onChange={(e) => {
                  setVerifiedCaseId(e.target.value);
                  setSelectedVerifiedStruct(null);
                }}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 shadow-sm focus:border-blue-500 focus:outline-none"
              >
                {(cohortData?.cases || []).map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_id} — {c.role} ({c.macro_foreground_dsc ? `DSC ${c.macro_foreground_dsc}` : c.cohort})
                  </option>
                ))}
              </select>
            ) : (
              <select
                value={currentPatientId}
                onChange={(e) => setSelectedPatient(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 shadow-sm focus:border-blue-500 focus:outline-none"
              >
                {mockPatients.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} — {p.name} ({p.kneeSide} Knee)
                  </option>
                ))}
              </select>
            )}

            <div className="flex items-center gap-1">
              <button
                onClick={() => handleExportMesh('STL')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 shadow-sm transition-colors cursor-pointer"
              >
                <Download className="h-4 w-4" />
                Export STL
              </button>
            </div>
          </div>
        </div>

        {/* Verified OAIZIB-CM Mode Banner + Live STL Canvas */}
        {viewerMode === 'verified' && verifiedCase ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6 rounded-xl border border-blue-200 bg-blue-50/30 p-4 shadow-sm text-xs">
              <div>
                <span className="text-slate-500 block">Active Case</span>
                <span className="font-bold text-slate-900">{verifiedCase.case_id} ({verifiedCase.cohort})</span>
              </div>
              <div>
                <span className="text-slate-500 block">Macro 3D DSC</span>
                <span className="font-bold text-blue-700">{verifiedCase.macro_foreground_dsc ?? '—'}</span>
              </div>
              <div>
                <span className="text-slate-500 block">Extraction Pipeline</span>
                <span className="font-semibold text-slate-800">1-Pad Marching Cubes (mm)</span>
              </div>
              <div>
                <span className="text-slate-500 block">Topology Mode</span>
                <span className="font-semibold text-emerald-700">
                  {meshVariant === 'lcc' ? 'Explicit LCC-Cleaned' : 'Raw Conservative (No Pruning)'}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block">Selected Structure</span>
                <span className="font-semibold text-slate-800">{selectedVerifiedData?.name || 'Femur'}</span>
              </div>
              <div>
                <span className="text-slate-500 block">QA Audit Status</span>
                <span className={`font-bold ${selectedVerifiedData?.qa_status === 'FAIL' ? 'text-amber-600' : 'text-emerald-600'}`}>
                  {selectedVerifiedData?.qa_status || 'AUDITED'}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <div className="lg:col-span-8 space-y-4">
                <VerifiedSTLViewer
                  structures={verifiedCase.structures}
                  variant={meshVariant}
                  visibility={verifiedVisibility}
                  opacity={opacity}
                  wireframe={wireframe}
                  selectedStructure={selectedVerifiedStruct}
                  onSelectStructure={setSelectedVerifiedStruct}
                />

                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="flex items-center justify-between mb-3 border-b border-slate-100 pb-2">
                    <div className="flex items-center gap-2">
                      <Box className="h-4 w-4 text-blue-600" />
                      <h3 className="text-sm font-semibold text-slate-900">
                        {selectedVerifiedData?.name} — Real Physical-Space Trimesh QA Metrics
                      </h3>
                    </div>
                    <span className="text-xs font-mono text-slate-500">
                      {meshVariant === 'lcc' ? 'LCC Export' : 'Raw Conservative Export'}
                    </span>
                  </div>
                  {selectedVerifiedData && (
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <span className="text-slate-400 block">Mesh Volume</span>
                        <span className="text-sm font-bold text-slate-900">
                          {(((meshVariant === 'lcc' && selectedVerifiedData.lcc_mesh_volume_mm3) ? selectedVerifiedData.lcc_mesh_volume_mm3 : selectedVerifiedData.mesh_volume_mm3 || 0) / 1000).toFixed(2)} cm³
                        </span>
                      </div>
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <span className="text-slate-400 block">Surface Area</span>
                        <span className="text-sm font-bold text-slate-900">
                          {((meshVariant === 'lcc' && selectedVerifiedData.lcc_surface_area_mm2) ? selectedVerifiedData.lcc_surface_area_mm2 : selectedVerifiedData.surface_area_mm2 || 0).toLocaleString()} mm²
                        </span>
                      </div>
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <span className="text-slate-400 block">3D Dice (DSC)</span>
                        <span className="text-sm font-bold text-blue-700">
                          {selectedVerifiedData.dsc ?? '—'}
                        </span>
                      </div>
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <span className="text-slate-400 block">Outside LCC %</span>
                        <span className={`text-sm font-bold ${(selectedVerifiedData.outside_lcc_voxel_pct || 0) > 5 ? 'text-amber-600' : 'text-emerald-700'}`}>
                          {selectedVerifiedData.outside_lcc_voxel_pct ?? '—'}%
                        </span>
                      </div>
                      <div className="rounded-lg bg-slate-50 p-2.5">
                        <span className="text-slate-400 block">Raw ΔV / Non-Manifold</span>
                        <span className="text-sm font-bold text-slate-900">
                          {selectedVerifiedData.relative_volume_error_pct ?? '—'}% / {selectedVerifiedData.non_manifold_edges ?? '—'}
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className="lg:col-span-4 space-y-4">
                <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                    <Sliders className="h-4 w-4 text-blue-600" />
                    Mesh Filter & Layer Controls
                  </h3>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <button
                      onClick={() => setMeshVariant('lcc')}
                      className={`rounded-lg border px-2.5 py-2 font-semibold cursor-pointer ${
                        meshVariant === 'lcc' ? 'border-emerald-600 bg-emerald-50 text-emerald-800' : 'border-slate-200 text-slate-600'
                      }`}
                    >
                      LCC-Cleaned STL
                    </button>
                    <button
                      onClick={() => setMeshVariant('raw')}
                      className={`rounded-lg border px-2.5 py-2 font-semibold cursor-pointer ${
                        meshVariant === 'raw' ? 'border-amber-600 bg-amber-50 text-amber-800' : 'border-slate-200 text-slate-600'
                      }`}
                    >
                      Raw Unfiltered STL
                    </button>
                  </div>

                  <div className="space-y-2 pt-1">
                    {verifiedCase.structures.map((s) => (
                      <div
                        key={s.slug}
                        onClick={() => setSelectedVerifiedStruct(s.name)}
                        className={`flex items-center justify-between rounded-lg p-2 text-xs cursor-pointer border ${
                          selectedVerifiedData?.name === s.name ? 'border-blue-500 bg-blue-50/50' : 'border-transparent bg-slate-50'
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span className="h-3 w-3 rounded-full" style={{ backgroundColor: s.color }} />
                          <div>
                            <span className="font-semibold text-slate-800 block">{s.name}</span>
                            <span className="text-[11px] text-slate-500">
                              DSC {s.dsc ?? '—'} • Out-LCC {s.outside_lcc_voxel_pct ?? '—'}%
                            </span>
                          </div>
                        </div>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setVerifiedVisibility((prev) => ({ ...prev, [s.slug]: !(prev[s.slug] ?? true) }));
                          }}
                          className="p-1 text-slate-500 hover:text-slate-800 cursor-pointer"
                        >
                          {(verifiedVisibility[s.slug] ?? true) ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4 text-slate-300" />}
                        </button>
                      </div>
                    ))}
                  </div>

                  <div className="pt-2 space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="font-medium text-slate-600">Model Opacity</span>
                      <span className="font-mono text-slate-700">{Math.round(opacity * 100)}%</span>
                    </div>
                    <input
                      type="range"
                      min={0.15}
                      max={1.0}
                      step={0.05}
                      value={opacity}
                      onChange={(e) => setOpacity(Number(e.target.value))}
                      className="w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
                    />
                  </div>

                  <div className="flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                    <span className="font-medium text-slate-700">Wireframe Mesh View</span>
                    <input
                      type="checkbox"
                      checked={wireframe}
                      onChange={(e) => setWireframe(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                    />
                  </div>
                </div>
              </div>
            </div>
          </>
        ) : (
          <>

        {/* 3D Reconstruction Specs Banner */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-xs">
          <div>
            <span className="text-slate-400 block">Reconstruction Method</span>
            <span className="font-semibold text-slate-800">{reconData?.method || 'Marching Cubes + Laplacian'}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Total Vertices</span>
            <span className="font-semibold text-slate-800">
              {reconData?.totalVertices ? reconData.totalVertices.toLocaleString() : '184,200'}
            </span>
          </div>
          <div>
            <span className="text-slate-400 block">Total Triangular Faces</span>
            <span className="font-semibold text-slate-800">
              {reconData?.totalFaces ? reconData.totalFaces.toLocaleString() : '368,400'}
            </span>
          </div>
          <div>
            <span className="text-slate-400 block">Mesh Quality</span>
            <span className="font-semibold text-emerald-600">Watertight 2-Manifold</span>
          </div>
          <div>
            <span className="text-slate-400 block">Anatomical Side</span>
            <span className="font-semibold text-slate-800">{patient.kneeSide} Knee</span>
          </div>
          <div>
            <span className="text-slate-400 block">ROSA Registration</span>
            <span className="font-semibold text-blue-600">Pre-Op Ready</span>
          </div>
        </div>

        {/* Main Work Area: 3D Viewport (8 cols) + Controls & Measurements (4 cols) */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* 3D Canvas Viewport */}
          <div className="lg:col-span-8 space-y-4">
            <KneeViewer onSelectBone={(bone) => setSelectedBone(bone)} />

            {/* Selected Bone Inspector */}
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between mb-3 border-b border-slate-100 pb-2">
                <div className="flex items-center gap-2">
                  <Box className="h-4 w-4 text-blue-600" />
                  <h3 className="text-sm font-semibold text-slate-900">
                    {selectedBone ? `${selectedBone} Anatomical Analysis` : 'Select a Bone for Inspection'}
                  </h3>
                </div>
                {selectedBone && (
                  <button
                    onClick={() => setSelectedBone(null)}
                    className="text-xs text-slate-400 hover:text-slate-600"
                  >
                    Clear Selection
                  </button>
                )}
              </div>

              {selectedBoneData ? (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <span className="text-slate-400 block">Volume</span>
                    <span className="text-base font-bold text-slate-900">{selectedBoneData.volume} cm³</span>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <span className="text-slate-400 block">Surface Area</span>
                    <span className="text-base font-bold text-slate-900">{selectedBoneData.surfaceArea} cm²</span>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <span className="text-slate-400 block">Triangular Mesh</span>
                    <span className="text-base font-bold text-slate-900">
                      {selectedBoneData.faces.toLocaleString()} faces
                    </span>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <span className="text-slate-400 block">ROSA Tracking Points</span>
                    <span className="text-base font-bold text-emerald-600">8 Fiducials</span>
                  </div>
                </div>
              ) : (
                <p className="text-xs text-slate-500 py-1">
                  Click directly on any bone mesh in the 3D viewport (Distal Femur, Proximal Tibia, or Patella) to
                  interrogate volumetric properties and surgical resection landmarks.
                </p>
              )}
            </div>
          </div>

          {/* Right Controls & Measurements Panel */}
          <div className="lg:col-span-4 space-y-4">
            {/* Display & Visibility Settings */}
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
                <Sliders className="h-4 w-4 text-blue-600" />
                3D Display Controls
              </h3>

              {/* Bone Layer Toggles */}
              <div className="space-y-2 mb-4">
                <div className="flex items-center justify-between rounded-lg bg-slate-50 p-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="h-3 w-3 rounded-full bg-[#E8B960]" />
                    <span className="font-semibold text-slate-800">Distal Femur</span>
                  </div>
                  <button
                    onClick={() => setShowFemur(!showFemur)}
                    className="p-1 text-slate-500 hover:text-slate-800"
                  >
                    {showFemur ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4 text-slate-300" />}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-lg bg-slate-50 p-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="h-3 w-3 rounded-full bg-[#60A8E8]" />
                    <span className="font-semibold text-slate-800">Proximal Tibia & Fibula</span>
                  </div>
                  <button
                    onClick={() => setShowTibia(!showTibia)}
                    className="p-1 text-slate-500 hover:text-slate-800"
                  >
                    {showTibia ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4 text-slate-300" />}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-lg bg-slate-50 p-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="h-3 w-3 rounded-full bg-[#78D89E]" />
                    <span className="font-semibold text-slate-800">Patella</span>
                  </div>
                  <button
                    onClick={() => setShowPatella(!showPatella)}
                    className="p-1 text-slate-500 hover:text-slate-800"
                  >
                    {showPatella ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4 text-slate-300" />}
                  </button>
                </div>
              </div>

              {/* Opacity Slider */}
              <div className="mb-4 space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="font-medium text-slate-600">Model Opacity</span>
                  <span className="font-mono text-slate-700">{Math.round(opacity * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.15}
                  max={1.0}
                  step={0.05}
                  value={opacity}
                  onChange={(e) => setOpacity(Number(e.target.value))}
                  className="w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
                />
              </div>

              {/* Wireframe Mode Toggle */}
              <div className="flex items-center justify-between border-t border-slate-100 pt-3 text-xs">
                <span className="font-medium text-slate-700">Wireframe Mesh View</span>
                <input
                  type="checkbox"
                  checked={wireframe}
                  onChange={(e) => setWireframe(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                />
              </div>
            </div>

            {/* Surgical Landmarks & Axis Overlays */}
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
                <Compass className="h-4 w-4 text-blue-600" />
                Anatomical Overlays & References
              </h3>

              <div className="space-y-2.5 text-xs">
                <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 hover:bg-slate-100 cursor-pointer transition-colors">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-red-500" />
                    <span className="font-medium text-slate-800">Mechanical Axis (Hip-Knee-Ankle)</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={showMechanicalAxis}
                    onChange={(e) => setShowMechanicalAxis(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                  />
                </label>

                <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 hover:bg-slate-100 cursor-pointer transition-colors">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-emerald-500" />
                    <span className="font-medium text-slate-800">Transepicondylar Axis (TEA)</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={showTEA}
                    onChange={(e) => setShowTEA(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                  />
                </label>

                <label className="flex items-center justify-between p-2 rounded-lg bg-slate-50 hover:bg-slate-100 cursor-pointer transition-colors">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-cyan-500" />
                    <span className="font-medium text-slate-800">Transverse Joint Line Plane</span>
                  </div>
                  <input
                    type="checkbox"
                    checked={showJointLine}
                    onChange={(e) => setShowJointLine(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                  />
                </label>
              </div>
            </div>

            {/* Pre-Op Measurements Summary */}
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <h3 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
                <Activity className="h-4 w-4 text-blue-600" />
                Anatomical Morphometry
              </h3>

              <div className="space-y-2 text-xs">
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Hip-Knee-Ankle (HKA)</span>
                  <span className="font-semibold text-slate-800">
                    {measurements?.hipKneeAnkleAngle || 178.2}° (Varus)
                  </span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">TEA Axis Length</span>
                  <span className="font-semibold text-slate-800">
                    {measurements?.transEpicondylarAxisLength || 78.4} mm
                  </span>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Femoral AP / ML</span>
                  <span className="font-semibold text-slate-800">
                    {measurements?.femoralDimensionAP || 64.2} / {measurements?.femoralDimensionML || 71.8} mm
                  </span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-slate-500">Tibial Posterior Slope</span>
                  <span className="font-semibold text-slate-800">{measurements?.tibialSlope || 3.5}°</span>
                </div>
              </div>
            </div>

            {/* Next Step Action Button */}
            <Link href="/planning">
              <div className="w-full flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 py-3 text-sm font-bold text-white shadow-md hover:from-blue-700 hover:to-indigo-700 transition-all cursor-pointer">
                Proceed to ROSA Surgical Planning
                <ArrowRight className="h-4 w-4" />
              </div>
            </Link>
          </div>
        </div>
          </>
        )}
      </div>
    </AppLayout>
  );
}
