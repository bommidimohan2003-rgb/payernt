import React, { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Search,
  Plus,
  RefreshCw,
  X,
  HelpCircle,
  ChevronDown,
  ChevronUp,
  ArrowUp,
  ArrowDown,
  Edit2,
  Trash2,
  Eye,
  EyeOff,
  AlertTriangle,
  ShieldAlert,
  Info,
} from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Modal } from "../components/layout/Modal";
import {
  deliveryFaqsService,
  DeliveryFaq,
  DELIVERY_FAQ_CATEGORIES,
  CreateFaqPayload,
} from "../services/deliveryFaqs";
import { isSuperAdminUser } from "../services/deliveryPartners";

export default function DeliveryFaqs() {
  const queryClient = useQueryClient();

  // Search & Filter State
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("ALL");
  const [publishedFilter, setPublishedFilter] = useState<string>("ALL");

  // Create / Edit Modal State
  const [isFormModalOpen, setIsFormModalOpen] = useState(false);
  const [editingFaq, setEditingFaq] = useState<DeliveryFaq | null>(null);
  const [formCategory, setFormCategory] = useState<string>(DELIVERY_FAQ_CATEGORIES[0]);
  const [formQuestion, setFormQuestion] = useState("");
  const [formAnswer, setFormAnswer] = useState("");
  const [formSortOrder, setFormSortOrder] = useState<number>(0);
  const [formIsPublished, setFormIsPublished] = useState<boolean>(true);

  // Expanded Preview State
  const [expandedPreviewIds, setExpandedPreviewIds] = useState<Record<string, boolean>>({});

  // Delete Confirm Modal State (Superadmin only)
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);
  const [faqToDelete, setFaqToDelete] = useState<DeliveryFaq | null>(null);

  // Detect Superadmin role
  const isSuperAdmin = useMemo(() => isSuperAdminUser(), []);

  // Search Debounce Effect
  React.useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchQuery.trim());
    }, 300);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  // Query: List FAQs
  const {
    data: faqsData,
    isLoading,
    isError,
    error,
    isRefetching,
    refetch,
  } = useQuery({
    queryKey: [
      "admin-delivery-faqs",
      selectedCategory,
      publishedFilter,
      debouncedSearch,
    ],
    queryFn: () =>
      deliveryFaqsService.listFaqs({
        category: selectedCategory,
        published: publishedFilter,
        q: debouncedSearch,
        limit: 100,
        offset: 0,
      }),
    refetchOnWindowFocus: false,
    staleTime: 10000,
  });

  const faqs = faqsData?.faqs || [];

  // Group FAQs by Category
  const groupedFaqs = useMemo(() => {
    const groups: Record<string, DeliveryFaq[]> = {};
    for (const faq of faqs) {
      if (!groups[faq.category]) {
        groups[faq.category] = [];
      }
      groups[faq.category].push(faq);
    }
    // Sort items within each category by sortOrder ASC
    for (const cat in groups) {
      groups[cat].sort((a, b) => a.sortOrder - b.sortOrder);
    }
    return groups;
  }, [faqs]);

  // Mutation: Create FAQ
  const createMutation = useMutation({
    mutationFn: (payload: CreateFaqPayload) => deliveryFaqsService.createFaq(payload),
    onSuccess: () => {
      toast.success("Delivery FAQ created successfully");
      setIsFormModalOpen(false);
      resetForm();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-faqs"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to create FAQ";
      toast.error(msg);
    },
  });

  // Mutation: Update FAQ
  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<CreateFaqPayload> }) =>
      deliveryFaqsService.updateFaq(id, payload),
    onSuccess: () => {
      toast.success("Delivery FAQ updated successfully");
      setIsFormModalOpen(false);
      resetForm();
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-faqs"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to update FAQ";
      toast.error(msg);
    },
  });

  // Mutation: Reorder FAQs
  const reorderMutation = useMutation({
    mutationFn: (items: { id: string; sortOrder: number }[]) =>
      deliveryFaqsService.reorderFaqs(items),
    onSuccess: () => {
      toast.success("FAQ order updated");
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-faqs"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to reorder FAQs";
      toast.error(msg);
    },
  });

  // Mutation: Publish / Unpublish Toggle
  const togglePublishMutation = useMutation({
    mutationFn: async ({ id, currentPublished }: { id: string; currentPublished: boolean }) => {
      if (currentPublished) {
        return deliveryFaqsService.unpublishFaq(id);
      } else {
        return deliveryFaqsService.publishFaq(id);
      }
    },
    onSuccess: (isPub) => {
      toast.success(`FAQ ${isPub ? "published" : "unpublished"} successfully`);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-faqs"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to toggle publish status";
      toast.error(msg);
    },
  });

  // Mutation: Delete FAQ (Superadmin only)
  const deleteMutation = useMutation({
    mutationFn: (id: string) => deliveryFaqsService.deleteFaq(id),
    onSuccess: () => {
      toast.success("Delivery FAQ deleted");
      setIsDeleteModalOpen(false);
      setFaqToDelete(null);
      queryClient.invalidateQueries({ queryKey: ["admin-delivery-faqs"] });
    },
    onError: (err: any) => {
      const msg = err.response?.data?.detail || "Failed to delete FAQ";
      toast.error(msg);
    },
  });

  const resetForm = () => {
    setEditingFaq(null);
    setFormCategory(DELIVERY_FAQ_CATEGORIES[0]);
    setFormQuestion("");
    setFormAnswer("");
    setFormSortOrder(0);
    setFormIsPublished(true);
  };

  const handleOpenCreate = () => {
    resetForm();
    setIsFormModalOpen(true);
  };

  const handleOpenEdit = (faq: DeliveryFaq) => {
    setEditingFaq(faq);
    setFormCategory(faq.category);
    setFormQuestion(faq.question);
    setFormAnswer(faq.answer);
    setFormSortOrder(faq.sortOrder);
    setFormIsPublished(faq.isPublished);
    setIsFormModalOpen(true);
  };

  const handleSaveForm = () => {
    if (!formQuestion.trim()) {
      toast.error("Question cannot be empty");
      return;
    }
    if (!formAnswer.trim()) {
      toast.error("Answer cannot be empty");
      return;
    }

    if (editingFaq) {
      updateMutation.mutate({
        id: editingFaq.id,
        payload: {
          category: formCategory,
          question: formQuestion.trim(),
          answer: formAnswer.trim(),
          sortOrder: formSortOrder,
          isPublished: formIsPublished,
        },
      });
    } else {
      createMutation.mutate({
        category: formCategory,
        question: formQuestion.trim(),
        answer: formAnswer.trim(),
        sortOrder: formSortOrder,
        isPublished: formIsPublished,
      });
    }
  };

  const handleMove = (category: string, index: number, direction: "up" | "down") => {
    const catItems = [...(groupedFaqs[category] || [])];
    const targetIndex = direction === "up" ? index - 1 : index + 1;
    if (targetIndex < 0 || targetIndex >= catItems.length) return;

    // Swap sort orders
    const itemA = catItems[index];
    const itemB = catItems[targetIndex];

    const newOrderA = itemB.sortOrder;
    const newOrderB = itemA.sortOrder === itemB.sortOrder
      ? (direction === "up" ? itemB.sortOrder + 1 : itemB.sortOrder - 1)
      : itemA.sortOrder;

    reorderMutation.mutate([
      { id: itemA.id, sortOrder: newOrderA },
      { id: itemB.id, sortOrder: newOrderB },
    ]);
  };

  const togglePreview = (id: string) => {
    setExpandedPreviewIds((prev) => ({
      ...prev,
      [id]: !prev[id],
    }));
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[var(--admin-text-primary)]">Delivery FAQs</h1>
          <p className="text-sm text-[var(--admin-text-secondary)] mt-1">
            Frequently asked questions and guides published to the field delivery partner fleet.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => refetch()}
            disabled={isRefetching}
            className="p-2 text-xs font-medium rounded-lg bg-[var(--admin-card)] hover:bg-[var(--admin-elevated)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors inline-flex items-center gap-1.5 disabled:opacity-50"
            title="Refresh FAQs"
          >
            <RefreshCw className={cn("w-4 h-4", isRefetching && "animate-spin")} />
            <span className="hidden sm:inline">Refresh</span>
          </button>
          <button
            onClick={handleOpenCreate}
            className="px-3.5 py-2 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors inline-flex items-center gap-1.5 shadow-sm"
          >
            <Plus className="w-4 h-4" />
            <span>Create FAQ</span>
          </button>
        </div>
      </div>

      {/* Surface notice: Android app unbacked disclaimer */}
      <div className="flex items-start gap-2.5 p-3 rounded-xl bg-blue-500/10 border border-blue-500/20 text-blue-300 text-xs">
        <Info className="w-4 h-4 flex-shrink-0 mt-0.5 text-blue-400" />
        <span>
          Notice: The Android delivery app cannot show these FAQs until a partner-side FAQ read endpoint is deployed. This admin console manages authoring, category sorting, and publication state.
        </span>
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-wrap items-center gap-3 p-4 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)]">
        {/* Search */}
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-neutral-400" />
          <input
            type="text"
            placeholder="Search FAQs by question, answer, or ID..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] placeholder-neutral-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-neutral-400 hover:text-neutral-200"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {/* Category Filter */}
        <select
          value={selectedCategory}
          onChange={(e) => setSelectedCategory(e.target.value)}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Categories</option>
          {DELIVERY_FAQ_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        {/* Published Filter */}
        <select
          value={publishedFilter}
          onChange={(e) => setPublishedFilter(e.target.value)}
          className="px-2.5 py-1.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="ALL">All Publication States</option>
          <option value="true">Published Only</option>
          <option value="false">Unpublished / Draft</option>
        </select>
      </div>

      {/* Main Content Area: Loading / Error / Empty / Grouped List */}
      {isLoading ? (
        <div className="py-20 flex flex-col justify-center items-center gap-3 bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)]">
          <RefreshCw className="w-6 h-6 animate-spin text-neutral-400" />
          <p className="text-xs text-[var(--admin-text-secondary)]">Loading delivery FAQs...</p>
        </div>
      ) : isError ? (
        <div className="py-16 flex flex-col justify-center items-center gap-3 bg-[var(--admin-card)] rounded-xl border border-rose-500/20 text-center p-6">
          <AlertTriangle className="w-8 h-8 text-rose-400" />
          <p className="text-sm font-semibold text-[var(--admin-text-primary)]">
            Failed to load delivery FAQs
          </p>
          <p className="text-xs text-[var(--admin-text-secondary)] max-w-md">
            {(error as any)?.response?.data?.detail || "An unexpected error occurred while communicating with the server."}
          </p>
          <button
            onClick={() => refetch()}
            className="mt-2 px-3.5 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] hover:bg-[var(--admin-border)] text-[var(--admin-text-primary)] border border-[var(--admin-border)] transition-colors"
          >
            Retry
          </button>
        </div>
      ) : Object.keys(groupedFaqs).length === 0 ? (
        <div className="py-20 flex flex-col justify-center items-center gap-3 bg-[var(--admin-card)] rounded-xl border border-[var(--admin-border)] text-center p-6">
          <HelpCircle className="w-10 h-10 text-neutral-500" />
          <p className="text-sm font-semibold text-[var(--admin-text-primary)]">No FAQs yet</p>
          <p className="text-xs text-[var(--admin-text-secondary)] max-w-sm">
            Click &apos;Create FAQ&apos; to publish partner instructions and field guidelines.
          </p>
          <button
            onClick={handleOpenCreate}
            className="mt-2 px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white transition-colors"
          >
            Create FAQ
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {Object.entries(groupedFaqs).map(([category, items]) => (
            <div
              key={category}
              className="p-4 rounded-xl bg-[var(--admin-card)] border border-[var(--admin-border)] space-y-3"
            >
              <div className="flex items-center justify-between pb-2 border-b border-[var(--admin-border)]">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-[var(--admin-text-secondary)]">
                    {category}
                  </span>
                  <span className="px-2 py-0.5 text-[11px] font-medium rounded-full bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] border border-[var(--admin-border)]">
                    {items.length} {items.length === 1 ? "item" : "items"}
                  </span>
                </div>
              </div>

              {/* Cards within Category */}
              <div className="space-y-2.5">
                {items.map((faq, index) => {
                  const isPreviewOpen = Boolean(expandedPreviewIds[faq.id]);
                  return (
                    <div
                      key={faq.id}
                      className="p-3.5 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] hover:border-neutral-600 transition-colors space-y-2"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div className="flex items-center gap-2 flex-1">
                          {/* Order controls */}
                          <div className="flex items-center gap-0.5">
                            <button
                              onClick={() => handleMove(category, index, "up")}
                              disabled={index === 0 || reorderMutation.isPending}
                              className="p-1 rounded text-neutral-400 hover:text-neutral-100 hover:bg-[var(--admin-border)] disabled:opacity-30 disabled:hover:bg-transparent"
                              title="Move up"
                            >
                              <ArrowUp className="w-3.5 h-3.5" />
                            </button>
                            <button
                              onClick={() => handleMove(category, index, "down")}
                              disabled={index === items.length - 1 || reorderMutation.isPending}
                              className="p-1 rounded text-neutral-400 hover:text-neutral-100 hover:bg-[var(--admin-border)] disabled:opacity-30 disabled:hover:bg-transparent"
                              title="Move down"
                            >
                              <ArrowDown className="w-3.5 h-3.5" />
                            </button>
                          </div>

                          <span className="font-mono text-[11px] text-[var(--admin-text-secondary)] font-semibold">
                            #{faq.sortOrder}
                          </span>

                          <h3 className="text-xs font-semibold text-[var(--admin-text-primary)]">
                            {faq.question}
                          </h3>
                        </div>

                        {/* Action buttons */}
                        <div className="flex items-center gap-1.5 self-end sm:self-auto">
                          {/* Publish Toggle Button */}
                          <button
                            onClick={() =>
                              togglePublishMutation.mutate({
                                id: faq.id,
                                currentPublished: faq.isPublished,
                              })
                            }
                            disabled={togglePublishMutation.isPending}
                            className={cn(
                              "px-2 py-0.5 text-[11px] font-medium rounded-full border transition-colors inline-flex items-center gap-1",
                              faq.isPublished
                                ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30 hover:bg-emerald-500/20"
                                : "bg-neutral-500/10 text-neutral-400 border-neutral-500/30 hover:bg-neutral-500/20"
                            )}
                          >
                            {faq.isPublished ? (
                              <>
                                <Eye className="w-3 h-3" />
                                <span>Published</span>
                              </>
                            ) : (
                              <>
                                <EyeOff className="w-3 h-3" />
                                <span>Draft</span>
                              </>
                            )}
                          </button>

                          {/* Preview Toggle */}
                          <button
                            onClick={() => togglePreview(faq.id)}
                            className="p-1 text-xs rounded hover:bg-[var(--admin-border)] text-neutral-400 hover:text-neutral-100 transition-colors"
                            title="Toggle preview of answer"
                          >
                            {isPreviewOpen ? (
                              <ChevronUp className="w-3.5 h-3.5" />
                            ) : (
                              <ChevronDown className="w-3.5 h-3.5" />
                            )}
                          </button>

                          {/* Edit */}
                          <button
                            onClick={() => handleOpenEdit(faq)}
                            className="p-1 text-xs rounded hover:bg-[var(--admin-border)] text-neutral-400 hover:text-neutral-100 transition-colors"
                            title="Edit FAQ"
                          >
                            <Edit2 className="w-3.5 h-3.5" />
                          </button>

                          {/* Delete (Superadmin only) */}
                          {isSuperAdmin && (
                            <button
                              onClick={() => {
                                setFaqToDelete(faq);
                                setIsDeleteModalOpen(true);
                              }}
                              className="p-1 text-xs rounded hover:bg-rose-500/20 text-rose-400 transition-colors"
                              title="Delete FAQ (Superadmin)"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Preview Expander: Strictly renders text as plain text */}
                      {isPreviewOpen && (
                        <div className="p-3 mt-2 rounded bg-[var(--admin-card)] border border-[var(--admin-border)] text-xs text-[var(--admin-text-primary)]">
                          <span className="block text-[10px] font-semibold text-[var(--admin-text-secondary)] uppercase tracking-wider mb-1">
                            Preview of how it reads:
                          </span>
                          <div className="whitespace-pre-wrap break-words leading-relaxed text-xs">
                            {faq.answer}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / Edit Form Modal */}
      <Modal
        isOpen={isFormModalOpen}
        onClose={() => {
          setIsFormModalOpen(false);
          resetForm();
        }}
        title={editingFaq ? "Edit Delivery FAQ" : "Create Delivery FAQ"}
        size="lg"
      >
        <div className="space-y-4">
          {/* PII warning banner */}
          <div className="flex items-start gap-2 p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 text-xs">
            <ShieldAlert className="w-4 h-4 flex-shrink-0 mt-0.5 text-amber-400" />
            <span>
              Warning: Do not enter sensitive customer personal details or private credentials in FAQ answers.
            </span>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Category
            </label>
            <select
              value={formCategory}
              onChange={(e) => setFormCategory(e.target.value)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              {DELIVERY_FAQ_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Question
            </label>
            <input
              type="text"
              placeholder="e.g. How do I report a physical gear damage issue during pickup?"
              value={formQuestion}
              onChange={(e) => setFormQuestion(e.target.value)}
              className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
              Answer (Plain Text)
            </label>
            <textarea
              rows={6}
              placeholder="Provide clear step-by-step instructions for the delivery agent..."
              value={formAnswer}
              onChange={(e) => setFormAnswer(e.target.value)}
              className="w-full p-2.5 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] placeholder-neutral-500 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-y"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-[var(--admin-text-secondary)] mb-1">
                Sort Order
              </label>
              <input
                type="number"
                value={formSortOrder}
                onChange={(e) => setFormSortOrder(parseInt(e.target.value, 10) || 0)}
                className="w-full p-2 text-xs bg-[var(--admin-elevated)] border border-[var(--admin-border)] rounded-lg text-[var(--admin-text-primary)] focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>

            <div className="flex flex-col justify-end">
              <label className="flex items-center gap-2 cursor-pointer pb-2">
                <input
                  type="checkbox"
                  checked={formIsPublished}
                  onChange={(e) => setFormIsPublished(e.target.checked)}
                  className="rounded border-[var(--admin-border)] text-blue-600 focus:ring-blue-500 h-4 w-4"
                />
                <span className="text-xs font-medium text-[var(--admin-text-primary)]">
                  Publish immediately
                </span>
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-[var(--admin-border)]">
            <button
              onClick={() => {
                setIsFormModalOpen(false);
                resetForm();
              }}
              className="px-3.5 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:bg-[var(--admin-border)]"
            >
              Cancel
            </button>
            <button
              onClick={handleSaveForm}
              disabled={createMutation.isPending || updateMutation.isPending}
              className="px-4 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-50"
            >
              {createMutation.isPending || updateMutation.isPending ? "Saving..." : "Save FAQ"}
            </button>
          </div>
        </div>
      </Modal>

      {/* Delete Confirmation Modal (Superadmin only) */}
      <Modal
        isOpen={isDeleteModalOpen}
        onClose={() => {
          setIsDeleteModalOpen(false);
          setFaqToDelete(null);
        }}
        title="Delete Delivery FAQ"
        size="md"
      >
        <div className="space-y-4">
          <div className="flex items-start gap-3 p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs">
            <AlertTriangle className="w-5 h-5 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-rose-300">Permanent Action</p>
              <p className="mt-0.5">
                Are you sure you want to delete this FAQ? This action is restricted to superadmins and cannot be undone.
              </p>
            </div>
          </div>

          {faqToDelete && (
            <div className="p-3 rounded-lg bg-[var(--admin-elevated)] border border-[var(--admin-border)] text-xs space-y-1">
              <span className="font-mono text-[11px] text-[var(--admin-text-secondary)]">
                {faqToDelete.id}
              </span>
              <p className="font-semibold text-[var(--admin-text-primary)]">
                {faqToDelete.question}
              </p>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              onClick={() => {
                setIsDeleteModalOpen(false);
                setFaqToDelete(null);
              }}
              className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--admin-elevated)] text-[var(--admin-text-secondary)] hover:bg-[var(--admin-border)]"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                if (!faqToDelete) return;
                deleteMutation.mutate(faqToDelete.id);
              }}
              disabled={deleteMutation.isPending}
              className="px-4 py-1.5 text-xs font-semibold rounded-lg bg-rose-600 hover:bg-rose-500 text-white disabled:opacity-50"
            >
              {deleteMutation.isPending ? "Deleting..." : "Confirm Delete"}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
