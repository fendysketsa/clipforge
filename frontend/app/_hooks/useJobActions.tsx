"use client";

import { useCallback, useEffect, type Dispatch, type SetStateAction } from "react";
import toast from "react-hot-toast";
import {
  deleteAllJobClips,
  deleteFailedJobs,
  deleteJob,
  deleteJobClip,
  deleteJobs,
  deleteSelectedJobClips,
  updateJobClipStatus,
  type ClipDeleteResult,
} from "../../lib/apiClient";
import { TAB_JOB_STORAGE_KEY } from "../../lib/constants";
import type { ClipFile, ClipJob } from "../../types/clip.type";
import { DeleteAllToast } from "../_components/DeleteAllToast";

const isProcessJob = (item: ClipJob | null) =>
  item?.status === "queued" || item?.status === "running" || item?.status === "failed" || item?.status === "cancelled";

type UseJobActionsOptions = {
  job: ClipJob | null;
  jobs: ClipJob[];
  setJob: Dispatch<SetStateAction<ClipJob | null>>;
  setActiveJob: Dispatch<SetStateAction<ClipJob | null>>;
  loadJobs: () => Promise<ClipJob[]>;
  applyJobToForm: (job: ClipJob) => void;
  selectedHistoryJobIds: string[];
  setSelectedHistoryJobIds: Dispatch<SetStateAction<string[]>>;
  selectedClipUrls: string[];
  setSelectedClipUrls: Dispatch<SetStateAction<string[]>>;
};

export function useJobActions({
  job,
  jobs,
  setJob,
  setActiveJob,
  loadJobs,
  applyJobToForm,
  selectedHistoryJobIds,
  setSelectedHistoryJobIds,
  selectedClipUrls,
  setSelectedClipUrls,
}: UseJobActionsOptions) {
  useEffect(() => {
    setSelectedHistoryJobIds((current) =>
      current.filter((id) =>
        jobs.some((item) => item.id === id && item.status !== "queued" && item.status !== "running"),
      ),
    );
  }, [jobs, setSelectedHistoryJobIds]);

  useEffect(() => {
    setSelectedClipUrls((current) => current.filter((url) => job?.clips.some((clip) => clip.url === url)));
  }, [job, setSelectedClipUrls]);

  const handleDeleteAllConfirmed = useCallback(async () => {
    await toast.promise(deleteJobs(), {
      loading: "Membatalkan job aktif dan menghapus catatan proses...",
      success: "Catatan job proses berhasil dihapus. Clips tetap aman.",
      error: "Gagal menghapus job proses",
    });

    setActiveJob(null);
    setJob((current) => (isProcessJob(current) ? null : current));
    window.sessionStorage.removeItem(TAB_JOB_STORAGE_KEY);
    setSelectedHistoryJobIds([]);
    await loadJobs();
  }, [loadJobs, setActiveJob, setJob, setSelectedHistoryJobIds]);

  const handleSelectHistoryJob = useCallback((selectedJob: ClipJob) => {
    setJob(selectedJob);
    applyJobToForm(selectedJob);
    window.dispatchEvent(new Event("clipforge:open-results"));
  }, [applyJobToForm, setJob]);

  const handleDeleteAll = useCallback(() => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus job proses?"
        description="Catatan job queued, running, failed, dan cancelled akan dihapus. Job completed, clips, dan file hasil video tidak akan dihapus."
        confirmLabel="Hapus Job Proses"
        onConfirm={handleDeleteAllConfirmed}
      />
    ), { duration: Infinity });
  }, [handleDeleteAllConfirmed]);

  const handleToggleHistoryJobSelection = useCallback((jobId: string) => {
    setSelectedHistoryJobIds((current) =>
      current.includes(jobId) ? current.filter((id) => id !== jobId) : [...current, jobId],
    );
  }, [setSelectedHistoryJobIds]);

  const handleDeleteSelectedConfirmed = useCallback(async () => {
    const ids = selectedHistoryJobIds;
    if (!ids.length) return;

    await toast.promise(Promise.all(ids.map((id) => deleteJob(id))), {
      loading: "Menghapus riwayat terpilih...",
      success: `${ids.length} riwayat berhasil dihapus.`,
      error: "Gagal menghapus riwayat terpilih",
    });

    setSelectedHistoryJobIds([]);
    setActiveJob((current) => (current && ids.includes(current.id) ? null : current));
    setJob((current) => (current && ids.includes(current.id) ? null : current));
    await loadJobs();
  }, [loadJobs, selectedHistoryJobIds, setActiveJob, setJob, setSelectedHistoryJobIds]);

  const handleDeleteSelected = useCallback(() => {
    if (!selectedHistoryJobIds.length) return;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${selectedHistoryJobIds.length} riwayat terpilih?`}
        description="Riwayat yang dicentang akan dihapus dari daftar beserta file output yang terkait."
        confirmLabel="Hapus Terpilih"
        onConfirm={handleDeleteSelectedConfirmed}
      />
    ), { duration: Infinity });
  }, [handleDeleteSelectedConfirmed, selectedHistoryJobIds.length]);

  const handleDeleteHistoryJobConfirmed = useCallback(async (jobId: string) => {
    await toast.promise(deleteJob(jobId), {
      loading: "Menghapus kartu riwayat...",
      success: "Kartu riwayat berhasil dihapus.",
      error: (error) => error instanceof Error ? error.message : "Gagal menghapus kartu riwayat",
    });

    setSelectedHistoryJobIds((current) => current.filter((id) => id !== jobId));
    setActiveJob((current) => (current?.id === jobId ? null : current));
    setJob((current) => (current?.id === jobId ? null : current));
    await loadJobs();
  }, [loadJobs, setActiveJob, setJob, setSelectedHistoryJobIds]);

  const handleDeleteHistoryJob = useCallback((jobId: string) => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus kartu riwayat ini?"
        description="Ini menghapus kartu dan file lokal. Posting di TikTok atau YouTube tetap ada. Jika upload sedang berjalan, penghapusan ditahan."
        confirmLabel="Hapus Kartu"
        onConfirm={() => handleDeleteHistoryJobConfirmed(jobId)}
      />
    ), { duration: Infinity });
  }, [handleDeleteHistoryJobConfirmed]);

  const handleDeleteFailedConfirmed = useCallback(async () => {
    await toast.promise(deleteFailedJobs(), {
      loading: "Membersihkan riwayat gagal...",
      success: "Riwayat gagal berhasil dibersihkan.",
      error: "Gagal membersihkan riwayat gagal",
    });

    setSelectedHistoryJobIds([]);
    setActiveJob((current) =>
      current && (current.status === "failed" || current.status === "cancelled") ? null : current,
    );
    setJob((current) =>
      current && (current.status === "failed" || current.status === "cancelled") ? null : current,
    );
    await loadJobs();
  }, [loadJobs, setActiveJob, setJob, setSelectedHistoryJobIds]);

  const handleDeleteFailed = useCallback(() => {
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title="Hapus semua riwayat gagal?"
        description="Semua proses failed dan dibatalkan akan dihapus supaya riwayat tetap bersih."
        confirmLabel="Hapus Gagal"
        onConfirm={handleDeleteFailedConfirmed}
      />
    ), { duration: Infinity });
  }, [handleDeleteFailedConfirmed]);

  const applyClipDeleteResult = useCallback(
    async (jobId: string, result: ClipDeleteResult) => {
      setActiveJob((current) => (current?.id === jobId ? result.job : current));
      setJob((current) => (current?.id === jobId ? result.job : current));
      setSelectedClipUrls((current) =>
        result.job ? current.filter((url) => result.job?.clips.some((clip) => clip.url === url)) : [],
      );
      await loadJobs();
    },
    [loadJobs, setActiveJob, setJob, setSelectedClipUrls],
  );

  const handleDeleteClipConfirmed = useCallback(
    async (jobId: string, clip: ClipFile) => {
      const result = await toast.promise(deleteJobClip(jobId, clip.url), {
        loading: "Menghapus file output...",
        success: "File output berhasil dihapus.",
        error: "Gagal menghapus file output",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteClip = useCallback(
    (clip: ClipFile) => {
      if (!job) return;
      const jobId = job.id;
      toast((item) => (
        <DeleteAllToast
          toastId={item.id}
          title={`Hapus ${clip.name}?`}
          description="File clip dan file pendukungnya di folder outputs akan dihapus."
          confirmLabel="Hapus File"
          onConfirm={() => handleDeleteClipConfirmed(jobId, clip)}
        />
      ), { duration: Infinity });
    },
    [handleDeleteClipConfirmed, job],
  );

  const handleDeleteAllClipsConfirmed = useCallback(
    async (jobId: string, clipCount: number) => {
      const result = await toast.promise(deleteAllJobClips(jobId), {
        loading: "Menghapus semua klip sukses...",
        success: `${clipCount} klip sukses dan riwayatnya berhasil dihapus.`,
        error: "Gagal menghapus semua klip sukses",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteAllClips = useCallback(() => {
    if (!job || !job.clips.length) return;

    const jobId = job.id;
    const clipCount = job.clips.length;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${clipCount} klip sukses?`}
        description="Semua file clip di hasil job ini beserta thumbnail, prompt, dan caption pendukungnya akan dihapus dari outputs."
        confirmLabel="Hapus Semua Klip"
        onConfirm={() => handleDeleteAllClipsConfirmed(jobId, clipCount)}
      />
    ), { duration: Infinity });
  }, [handleDeleteAllClipsConfirmed, job]);

  const handleToggleClipSelection = useCallback((clipUrl: string) => {
    setSelectedClipUrls((current) =>
      current.includes(clipUrl) ? current.filter((url) => url !== clipUrl) : [...current, clipUrl],
    );
  }, [setSelectedClipUrls]);

  const handleToggleAllClipSelection = useCallback(() => {
    setSelectedClipUrls((current) => {
      const clipUrls = job?.clips.map((clip) => clip.url) ?? [];
      if (clipUrls.length > 0 && current.length === clipUrls.length) return [];
      return clipUrls;
    });
  }, [job, setSelectedClipUrls]);

  const handleDeleteSelectedClipsConfirmed = useCallback(
    async (jobId: string, clipUrls: string[]) => {
      const result = await toast.promise(deleteSelectedJobClips(jobId, clipUrls), {
        loading: "Menghapus klip terpilih...",
        success: `${clipUrls.length} klip terpilih berhasil dihapus.`,
        error: "Gagal menghapus klip terpilih",
      });

      await applyClipDeleteResult(jobId, result);
    },
    [applyClipDeleteResult],
  );

  const handleDeleteSelectedClips = useCallback(() => {
    if (!job || !selectedClipUrls.length) return;

    const jobId = job.id;
    const clipUrls = selectedClipUrls;
    toast((item) => (
      <DeleteAllToast
        toastId={item.id}
        title={`Hapus ${clipUrls.length} klip terpilih?`}
        description="Klip yang dicentang beserta file thumbnail, prompt, dan caption pendukungnya akan dihapus dari outputs. Jika semua klip job ini habis, riwayatnya ikut dihapus."
        confirmLabel="Hapus Terpilih"
        onConfirm={() => handleDeleteSelectedClipsConfirmed(jobId, clipUrls)}
      />
    ), { duration: Infinity });
  }, [handleDeleteSelectedClipsConfirmed, job, selectedClipUrls]);

  const handleToggleClipCorrect = useCallback(
    async (clip: ClipFile, isCorrect: boolean) => {
      if (!job) return;

      const previousJob = job;
      setJob((current) => {
        if (!current) return current;
        return {
          ...current,
          clips: current.clips.map((item) =>
            item.url === clip.url ? { ...item, is_correct: isCorrect } : item,
          ),
        };
      });

      try {
        const nextJob = await updateJobClipStatus(job.id, clip.url, isCorrect);
        setJob((current) => (current?.id === nextJob.id ? nextJob : current));
        await loadJobs();
      } catch (updateError) {
        setJob(previousJob);
        toast.error(updateError instanceof Error ? updateError.message : "Gagal menyimpan status clip");
      }
    },
    [job, loadJobs, setJob],
  );

  return {
    handleDeleteAll,
    handleDeleteFailed,
    handleDeleteHistoryJob,
    handleDeleteSelected,
    handleToggleHistoryJobSelection,
    handleSelectHistoryJob,
    handleDeleteClip,
    handleDeleteAllClips,
    handleDeleteSelectedClips,
    handleToggleClipSelection,
    handleToggleAllClipSelection,
    handleToggleClipCorrect,
  };
}
