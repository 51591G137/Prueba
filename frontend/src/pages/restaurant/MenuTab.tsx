import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { Clock, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { CategoryResponse, ItemResponse, MenuScheduleInput } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatEur } from "@/lib/utils";

const DAY_LABELS = ["L", "M", "X", "J", "V", "S", "D"];

interface ScheduleDraft {
  days: number[];
  starts_at: string;
  ends_at: string;
}

export function MenuTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const canManage = hasPriv("menu.manage");

  const [categories, setCategories] = React.useState<CategoryResponse[]>([]);
  const [archivedCategories, setArchivedCategories] = React.useState<CategoryResponse[]>([]);
  const [items, setItems] = React.useState<ItemResponse[]>([]);
  const [showArchived, setShowArchived] = React.useState(false);

  const [catName, setCatName] = React.useState("");
  const [catModalOpen, setCatModalOpen] = React.useState(false);
  const [editingCat, setEditingCat] = React.useState<CategoryResponse | null>(null);
  const [ecName, setEcName] = React.useState("");
  const [ecPosition, setEcPosition] = React.useState("0");
  const [ecActive, setEcActive] = React.useState(true);
  const [ecVisibleMenu, setEcVisibleMenu] = React.useState(true);
  const [ecSchedules, setEcSchedules] = React.useState<ScheduleDraft[]>([]);

  const [modalOpen, setModalOpen] = React.useState(false);
  const [editing, setEditing] = React.useState<ItemResponse | null>(null);
  const [name, setName] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [price, setPrice] = React.useState("10.00");
  const [taxRate, setTaxRate] = React.useState("10.00");
  const [needsKitchen, setNeedsKitchen] = React.useState(true);
  const [active, setActive] = React.useState(true);
  const [selectedCats, setSelectedCats] = React.useState<number[]>([]);

  const load = React.useCallback(async () => {
    try {
      const [cats, archCats, menuItems] = await Promise.all([
        api.get<CategoryResponse[]>(`/api/restaurants/${restaurant.id}/categories`),
        canManage
          ? api.get<CategoryResponse[]>(`/api/restaurants/${restaurant.id}/categories?archived=1`)
          : Promise.resolve([]),
        api.get<ItemResponse[]>(
          `/api/restaurants/${restaurant.id}/menu${showArchived && canManage ? "?archived=1" : ""}`,
        ),
      ]);
      setCategories(cats);
      setArchivedCategories(archCats);
      setItems(menuItems);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Error cargando carta.");
    }
  }, [restaurant.id, showArchived, canManage]);

  React.useEffect(() => {
    void load();
  }, [load]);

  const createCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!catName.trim()) return;
    try {
      await api.post(`/api/restaurants/${restaurant.id}/categories`, {
        name: catName.trim(),
        position: categories.length,
        visible_menu: true,
      });
      setCatName("");
      toast.success("Categoría creada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear la categoría.");
    }
  };

  const openEditCategory = (cat: CategoryResponse) => {
    setEditingCat(cat);
    setEcName(cat.name);
    setEcPosition(String(cat.position));
    setEcActive(cat.active);
    setEcVisibleMenu(cat.visible_menu);
    setEcSchedules(
      (cat.schedules ?? []).map((s) => ({
        days: [...s.days],
        starts_at: s.starts_at || "",
        ends_at: s.ends_at || "",
      })),
    );
    setCatModalOpen(true);
  };

  const saveCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingCat) return;
    try {
      await api.patch(`/api/categories/${editingCat.id}`, {
        name: ecName,
        position: Number.parseInt(ecPosition || "0", 10),
        active: ecActive,
        visible_menu: ecVisibleMenu,
      });
      const schedulesPayload: MenuScheduleInput[] = ecSchedules.map((s) => ({
        days: s.days,
        starts_at: s.starts_at || null,
        ends_at: s.ends_at || null,
      }));
      await api.put(`/api/categories/${editingCat.id}/schedules`, { schedules: schedulesPayload });
      toast.success("Categoría y horarios guardados.");
      setCatModalOpen(false);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo guardar la categoría.");
    }
  };

  const deleteCategory = async (id: number) => {
    try {
      await api.del(`/api/categories/${id}`);
      toast.success("Categoría retirada.");
      setCatModalOpen(false);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo retirar la categoría.");
    }
  };

  const restoreCategory = async (id: number) => {
    try {
      await api.post(`/api/categories/${id}/restore`, {});
      toast.success("Categoría restaurada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo restaurar la categoría.");
    }
  };

  const toggleScheduleDay = (index: number, day: number) => {
    setEcSchedules((prev) =>
      prev.map((s, idx) => {
        if (idx !== index) return s;
        const has = s.days.includes(day);
        return {
          ...s,
          days: has ? s.days.filter((d) => d !== day) : [...s.days, day].sort((a, b) => a - b),
        };
      }),
    );
  };

  const openCreate = () => {
    setEditing(null);
    setName("");
    setDescription("");
    setPrice("10.00");
    setTaxRate("10.00");
    setNeedsKitchen(true);
    setActive(true);
    setSelectedCats([]);
    setModalOpen(true);
  };

  const openEdit = (item: ItemResponse) => {
    setEditing(item);
    setName(item.name);
    setDescription(item.description || "");
    setPrice(item.price);
    setTaxRate(item.tax_rate);
    setNeedsKitchen(item.necesita_cocina);
    setActive(item.active);
    setSelectedCats(item.category_ids ?? []);
    setModalOpen(true);
  };

  const saveItem = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name,
      description: description || null,
      price,
      tax_rate: taxRate,
      necesita_cocina: needsKitchen,
      active,
      category_ids: selectedCats,
    };
    try {
      if (editing) {
        await api.patch(`/api/menu/${editing.id}`, payload);
        toast.success("Plato actualizado.");
      } else {
        await api.post(`/api/restaurants/${restaurant.id}/menu`, payload);
        toast.success("Plato añadido.");
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo guardar el plato.");
    }
  };

  const archiveItem = async (id: number) => {
    try {
      await api.del(`/api/menu/${id}`);
      toast.success("Plato retirado.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo retirar.");
    }
  };

  const restoreItem = async (id: number) => {
    try {
      await api.post(`/api/menu/${id}/restore`, {});
      toast.success("Plato restaurado.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo restaurar.");
    }
  };

  const catNameById = Object.fromEntries(categories.map((c) => [c.id, c.name]));

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium">Categorías ({categories.length}):</span>
              {categories.length === 0 && <span className="text-xs text-muted-foreground">Sin categorías</span>}
              {categories.map((cat) => (
                <div key={cat.id} className="inline-flex items-center gap-1 rounded-md border bg-muted/30 px-2 py-1 text-xs">
                  <span className="font-medium">{cat.name}</span>
                  <span className="text-muted-foreground">({cat.item_ids?.length ?? 0})</span>
                  {!cat.active && <Badge variant="destructive" className="text-[10px] px-1 py-0">Agotada</Badge>}
                  {!cat.visible_menu && <Badge variant="outline" className="text-[10px] px-1 py-0">Oculta</Badge>}
                  {(cat.schedules?.length ?? 0) > 0 && (
                    <Badge variant={cat.visible_now ? "success" : "warning"} className="text-[10px] px-1 py-0 gap-0.5">
                      <Clock className="h-2.5 w-2.5" />
                      {cat.visible_now ? "En horario" : "Fuera de horario"}
                    </Badge>
                  )}
                  {canManage && (
                    <button
                      type="button"
                      onClick={() => openEditCategory(cat)}
                      aria-label={`Editar ${cat.name}`}
                      className="ml-1 text-muted-foreground hover:text-foreground cursor-pointer"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                  )}
                </div>
              ))}
            </div>
            {canManage && (
              <form onSubmit={createCategory} className="flex items-center gap-2">
                <Input
                  value={catName}
                  onChange={(e) => setCatName(e.target.value)}
                  placeholder="Nueva categoría (Desayunos...)"
                  className="w-56 h-8"
                />
                <Button type="submit" size="sm" variant="outline">
                  Añadir
                </Button>
              </form>
            )}
          </div>

          {canManage && archivedCategories.length > 0 && (
            <details className="text-xs pt-1">
              <summary className="cursor-pointer text-muted-foreground">
                Categorías retiradas ({archivedCategories.length})
              </summary>
              <div className="flex flex-wrap gap-2 mt-2">
                {archivedCategories.map((cat) => (
                  <div key={cat.id} className="inline-flex items-center gap-2 rounded border px-2 py-1">
                    <span>{cat.name}</span>
                    <Button size="sm" variant="outline" className="h-6 text-xs px-2" onClick={() => void restoreCategory(cat.id)}>
                      <RotateCcw className="h-3 w-3" /> Restaurar
                    </Button>
                  </div>
                ))}
              </div>
            </details>
          )}
        </CardContent>
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Carta ({items.length})</h2>
        <div className="flex items-center gap-3">
          {canManage && (
            <label className="text-xs flex items-center gap-1.5 cursor-pointer">
              <input
                type="checkbox"
                checked={showArchived}
                onChange={(e) => setShowArchived(e.target.checked)}
              />
              Ver retirados
            </label>
          )}
          {canManage && (
            <Button size="sm" onClick={openCreate}>
              <Plus className="h-4 w-4" /> Nuevo plato
            </Button>
          )}
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((item) => (
          <Card key={item.id} className={item.archived ? "opacity-75" : ""}>
            <CardHeader className="pb-2">
              <div className="flex items-start justify-between gap-2">
                <CardTitle>{item.name}</CardTitle>
                <span className="font-bold text-primary whitespace-nowrap">{formatEur(item.price)}</span>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              {item.description && <p className="text-xs text-muted-foreground">{item.description}</p>}
              <div className="flex flex-wrap gap-1.5">
                <Badge variant="outline">IVA {item.tax_rate}%</Badge>
                <Badge variant={item.necesita_cocina ? "warning" : "secondary"}>
                  {item.necesita_cocina ? "Cocina" : "Barra"}
                </Badge>
                {!item.available && (
                  <Badge variant="destructive">
                    {item.active ? "Agotado (categoría)" : "No disponible"}
                  </Badge>
                )}
                {item.archived && <Badge variant="destructive">Archivado</Badge>}
                {(item.category_ids ?? []).map((cid) => (
                  <Badge key={cid} variant="secondary">{catNameById[cid] || `#${cid}`}</Badge>
                ))}
              </div>
              {canManage && (
                <div className="flex gap-2 pt-1">
                  {item.archived ? (
                    <Button size="sm" variant="outline" className="w-full" onClick={() => void restoreItem(item.id)}>
                      <RotateCcw className="h-3.5 w-3.5" /> Restaurar
                    </Button>
                  ) : (
                    <>
                      <Button size="sm" variant="outline" className="flex-1" onClick={() => openEdit(item)}>
                        Editar
                      </Button>
                      <Button size="icon" variant="ghost" onClick={() => void archiveItem(item.id)}>
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Dialog open={catModalOpen} onOpenChange={setCatModalOpen}>
        <DialogHeader>
          <DialogTitle>Editar categoría</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveCategory} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <div className="col-span-2 space-y-1.5">
              <Label htmlFor="ec-name">Nombre</Label>
              <Input id="ec-name" required maxLength={80} value={ecName} onChange={(e) => setEcName(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="ec-pos">Orden</Label>
              <Input
                id="ec-pos"
                type="number"
                min={0}
                max={9999}
                required
                value={ecPosition}
                onChange={(e) => setEcPosition(e.target.value)}
              />
            </div>
          </div>
          <div className="flex flex-wrap gap-4">
            <label className="text-sm flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={ecActive} onChange={(e) => setEcActive(e.target.checked)} />
              Disponible ahora
            </label>
            <label className="text-sm flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={ecVisibleMenu} onChange={(e) => setEcVisibleMenu(e.target.checked)} />
              Se enseña en la carta
            </label>
          </div>

          <div className="space-y-2 border-t pt-3">
            <div className="flex items-center justify-between">
              <Label>Horarios de visibilidad ({restaurant.timezone})</Label>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() =>
                  setEcSchedules((prev) => [...prev, { days: [0, 1, 2, 3, 4, 5, 6], starts_at: "", ends_at: "" }])
                }
              >
                <Plus className="h-3.5 w-3.5" /> Añadir horario
              </Button>
            </div>
            {ecSchedules.length === 0 ? (
              <p className="text-xs text-muted-foreground">Sin horarios: la categoría se enseña siempre.</p>
            ) : (
              <div className="space-y-2">
                {ecSchedules.map((sched, idx) => (
                  <div key={idx} className="rounded-md border p-2.5 space-y-2 bg-muted/20">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex gap-1.5">
                        {DAY_LABELS.map((label, day) => (
                          <label key={day} className="flex flex-col items-center text-[11px] font-medium cursor-pointer">
                            <input
                              type="checkbox"
                              checked={sched.days.includes(day)}
                              onChange={() => toggleScheduleDay(idx, day)}
                            />
                            {label}
                          </label>
                        ))}
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-6 text-xs text-destructive"
                        onClick={() => setEcSchedules((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        Quitar
                      </Button>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <Label className="text-xs">Desde</Label>
                        <Input
                          type="time"
                          value={sched.starts_at}
                          onChange={(e) =>
                            setEcSchedules((prev) =>
                              prev.map((s, i) => (i === idx ? { ...s, starts_at: e.target.value } : s)),
                            )
                          }
                          className="h-8"
                        />
                      </div>
                      <div>
                        <Label className="text-xs">Hasta</Label>
                        <Input
                          type="time"
                          value={sched.ends_at}
                          onChange={(e) =>
                            setEcSchedules((prev) =>
                              prev.map((s, i) => (i === idx ? { ...s, ends_at: e.target.value } : s)),
                            )
                          }
                          className="h-8"
                        />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <DialogFooter className="justify-between">
            {editingCat && (
              <Button type="button" variant="destructive" onClick={() => void deleteCategory(editingCat.id)}>
                Retirar categoría
              </Button>
            )}
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={() => setCatModalOpen(false)}>
                Cancelar
              </Button>
              <Button type="submit">Guardar</Button>
            </div>
          </DialogFooter>
        </form>
      </Dialog>

      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogHeader>
          <DialogTitle>{editing ? "Editar plato" : "Nuevo plato"}</DialogTitle>
        </DialogHeader>
        <form onSubmit={saveItem} className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="m-name">Nombre</Label>
            <Input id="m-name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="m-desc">Descripción</Label>
            <Input id="m-desc" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="m-price">Precio PVP (€)</Label>
              <Input id="m-price" required value={price} onChange={(e) => setPrice(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="m-tax">IVA / IGIC (%)</Label>
              <select
                id="m-tax"
                value={taxRate}
                onChange={(e) => setTaxRate(e.target.value)}
                className="flex h-9 w-full rounded-md border border-input bg-card px-2 text-sm"
              >
                <option value="10.00">10.00% (Hostelería IVA)</option>
                <option value="21.00">21.00% (Alcohol / General)</option>
                <option value="4.00">4.00% (Superreducido)</option>
                <option value="7.00">7.00% (IGIC general)</option>
                <option value="0.00">0.00% (Exento)</option>
              </select>
            </div>
          </div>
          <div className="flex flex-wrap gap-4 pt-1">
            <label className="text-sm flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={needsKitchen} onChange={(e) => setNeedsKitchen(e.target.checked)} />
              Va a cocina (si no, barra)
            </label>
            <label className="text-sm flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
              Disponible ahora
            </label>
          </div>
          {categories.length > 0 && (
            <div className="space-y-1.5">
              <Label>Categorías</Label>
              <div className="flex flex-wrap gap-2">
                {categories.map((cat) => (
                  <label key={cat.id} className="text-xs flex items-center gap-1.5 border rounded px-2 py-1 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedCats.includes(cat.id)}
                      onChange={(e) =>
                        setSelectedCats((prev) =>
                          e.target.checked ? [...prev, cat.id] : prev.filter((id) => id !== cat.id),
                        )
                      }
                    />
                    {cat.name}
                  </label>
                ))}
              </div>
            </div>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancelar</Button>
            <Button type="submit">{editing ? "Guardar" : "Crear"}</Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}
