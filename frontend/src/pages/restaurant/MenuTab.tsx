import * as React from "react";
import { useOutletContext } from "react-router-dom";
import { Plus, RotateCcw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/api/client";
import type { CategoryResponse, ItemResponse } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { RestaurantWorkspaceContext } from "@/pages/RestaurantLayout";
import { formatEur } from "@/lib/utils";

export function MenuTab() {
  const { restaurant, hasPriv } = useOutletContext<RestaurantWorkspaceContext>();
  const canManage = hasPriv("menu.manage");

  const [categories, setCategories] = React.useState<CategoryResponse[]>([]);
  const [items, setItems] = React.useState<ItemResponse[]>([]);
  const [showArchived, setShowArchived] = React.useState(false);

  const [catName, setCatName] = React.useState("");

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
      const [cats, menuItems] = await Promise.all([
        api.get<CategoryResponse[]>(`/api/restaurants/${restaurant.id}/categories`),
        api.get<ItemResponse[]>(
          `/api/restaurants/${restaurant.id}/menu${showArchived && canManage ? "?archived=1" : ""}`,
        ),
      ]);
      setCategories(cats);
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
        position: categories.length + 1,
        visible_menu: true,
      });
      setCatName("");
      toast.success("Categoría creada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo crear la categoría.");
    }
  };

  const deleteCategory = async (id: number) => {
    try {
      await api.del(`/api/categories/${id}`);
      toast.success("Categoría eliminada.");
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "No se pudo eliminar la categoría.");
    }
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
        <CardContent className="p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-medium">Categorías:</span>
            {categories.length === 0 && <span className="text-xs text-muted-foreground">Sin categorías</span>}
            {categories.map((cat) => (
              <Badge key={cat.id} variant="secondary" className="gap-1.5">
                {cat.name}
                {canManage && (
                  <button
                    type="button"
                    onClick={() => void deleteCategory(cat.id)}
                    className="hover:text-destructive cursor-pointer"
                  >
                    ×
                  </button>
                )}
              </Badge>
            ))}
          </div>
          {canManage && (
            <form onSubmit={createCategory} className="flex items-center gap-2">
              <Input
                value={catName}
                onChange={(e) => setCatName(e.target.value)}
                placeholder="Nueva categoría (Entrantes, Bebidas...)"
                className="w-60 h-8"
              />
              <Button type="submit" size="sm" variant="outline">
                Añadir
              </Button>
            </form>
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
                {!item.active && <Badge variant="destructive">No disponible</Badge>}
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
            <Button variant="outline" onClick={() => setModalOpen(false)}>Cancelar</Button>
            <Button type="submit">{editing ? "Guardar" : "Crear"}</Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}
