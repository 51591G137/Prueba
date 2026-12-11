# Acta y Decisiones de la Reunión — 11/12/2026

**Equipo:** Chus · Javi · Guillermo  
**Agenda relacionada:** [MEETING-2026-12-11.md](MEETING-2026-12-11.md)

---

## Decisiones acordadas

1. **Nuevo repositorio privado desde cero:**  
   Arrancar el proyecto en un repositorio privado limpio. Nombre tentativo: `unavidamejor`.

2. **Infraestructura y deploys en Render:**  
   Cada miembro del equipo tendrá su propia cuenta/instancia en Render para hacer deploys y consultar logs con total autonomía en cualquier momento.

3. **Stack de Frontend:**  
   React + `shadcn/ui` + CSS.

4. **Base de datos en local:**  
   Cambiar a PostgreSQL en entorno local (en lugar de SQLite) para mantener paridad con producción.

---

## Puntos abiertos / por decidir

- **Uso de este repositorio como referencia:**  
  Evaluar qué partes de este repositorio (modelo de datos, contratos API, lógica de negocio, documentación) se toman como referencia para el nuevo proyecto.

- **Replantear el Backend (Flask vs. FastAPI):**  
  Al empezar desde cero, valorar si conviene mantener Flask o pasar a FastAPI para esta aplicación.

---

## Próximos pasos

- **Chus:** Seguir probando y avanzando sobre este repositorio haciendo deploys en su propia instancia de Render.
- **Javi:** Revisar y refrescar el trabajo que había hecho en el repositorio antiguo del equipo.
- **Equipo:**
  - Confirmar el nombre definitivo del nuevo repositorio.
  - Definir qué piezas se reutilizan como referencia de este repositorio.
  - Decidir el framework de Backend (Flask o FastAPI).
