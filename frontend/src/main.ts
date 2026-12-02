import { Component, computed, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { bootstrapApplication } from '@angular/platform-browser';

interface Documento {
  id: string;
  titulo: string;
  url?: string;
  fragmento: { texto: string; resaltado: boolean }[];
  fragmento_es_resumen: boolean;
  dominio?: string;
  categoria?: string;
}

interface Resultados {
  total: number;
  pagina: number;
  resultados: Documento[];
  correccion: string | null;
  facetas: Record<ClaveFaceta, { valor: string; total: number }[]>;
}

type ClaveFaceta = 'dominio' | 'categoria' | 'idioma' | 'tipo' | 'fecha';

interface Trabajo {
  id: string;
  semilla: string;
  estado: string;
  documentos: number;
  excluidas_robots: number;
  errores: { url: string; error: string }[];
}

interface DocumentoIndexado {
  id: string;
  titulo: string;
  url?: string;
  dominio?: string;
  categoria?: string;
  idioma?: string;
  tipo?: string;
  indexado?: string;
}

interface PaginaDocumentos {
  total: number;
  pagina: number;
  documentos: DocumentoIndexado[];
}

type PestanaAdmin = 'rastreo' | 'importar' | 'documentos';

async function obtener<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error(`El servidor devolvió HTTP ${response.status}.`);
  }
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Revisa los valores ingresados.');
  }
  return data;
}

@Component({
  selector: 'brw-app',
  imports: [FormsModule],
  templateUrl: './app.html',
})
class App {
  readonly vista = signal<'busqueda' | 'admin'>('busqueda');
  readonly pestanaAdmin = signal<PestanaAdmin>('rastreo');
  readonly respuesta = signal<Resultados | null>(null);
  readonly enlaceXml = signal('');
  readonly buscando = signal(false);
  readonly sugerencias = signal<string[]>([]);
  readonly filtros = signal<Partial<Record<ClaveFaceta, string>>>({});
  readonly hayFiltros = computed(() => Object.keys(this.filtros()).length > 0);
  readonly grupos: { clave: ClaveFaceta; etiqueta: string }[] = [
    { clave: 'dominio', etiqueta: 'Dominio' }, { clave: 'categoria', etiqueta: 'Categoría' },
    { clave: 'idioma', etiqueta: 'Idioma' }, { clave: 'tipo', etiqueta: 'Tipo' },
    { clave: 'fecha', etiqueta: 'Fecha de indexación' },
  ];
  readonly error = signal('');
  readonly trabajos = signal<Trabajo[]>([]);
  readonly documentosIndexados = signal<DocumentoIndexado[]>([]);
  readonly totalDocumentos = signal(0);
  readonly paginaDocumentosActual = signal(1);
  readonly cargandoDocumentos = signal(false);
  readonly avisoDocumentos = signal('');
  readonly totalPaginasDocumentos = computed(() => Math.max(1, Math.ceil(this.totalDocumentos() / 20)));
  readonly avisoAdmin = signal('');
  readonly administrando = signal(false);
  readonly importando = signal(false);
  readonly avisoArchivo = signal('');
  consulta = '';
  semilla = '';
  paginas = 10;
  profundidad = 2;
  sinonimos = true;
  archivo?: File;
  categoriaArchivo = 'archivos';
  idiomaArchivo = 'es';
  private solicitud = 0;
  private solicitudDocumentos = 0;
  private esperaSugerencias?: ReturnType<typeof setTimeout>;
  private peticionSugerencias?: AbortController;

  programarSugerencias(value: string) {
    this.cerrarSugerencias();
    const prefijo = value.trim();
    if (prefijo.length < 2 || prefijo.length > 100) return;
    const controller = new AbortController();
    this.peticionSugerencias = controller;
    this.esperaSugerencias = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ prefijo });
        const respuesta = await obtener<{ sugerencias: string[] }>(`/api/sugerencias?${params}`, { signal: controller.signal });
        if (!controller.signal.aborted) this.sugerencias.set(respuesta.sugerencias);
      } catch (error) {
        if (!controller.signal.aborted) console.warn('No se pudieron cargar las sugerencias.', error);
      }
    }, 250);
  }

  cerrarSugerencias() {
    clearTimeout(this.esperaSugerencias);
    this.peticionSugerencias?.abort();
    this.sugerencias.set([]);
  }

  elegirSugerencia(value: string) {
    this.consulta = value;
    void this.buscar();
  }

  alternarFiltro(clave: ClaveFaceta, valor: string) {
    const filtros = { ...this.filtros() };
    if (filtros[clave] === valor) delete filtros[clave];
    else filtros[clave] = valor;
    this.filtros.set(filtros);
    void this.buscar();
  }

  limpiarFiltros() {
    this.filtros.set({});
    void this.buscar();
  }

  cambiarSinonimos(value: boolean) {
    this.sinonimos = value;
    if (this.respuesta()) void this.buscar();
  }

  async buscar(pagina = 1) {
    this.cerrarSugerencias();
    const solicitud = ++this.solicitud;
    this.buscando.set(true);
    this.error.set('');
    const params = new URLSearchParams({
      q: this.consulta.trim(), pagina: String(pagina), sinonimos: String(this.sinonimos),
    });
    for (const [clave, valor] of Object.entries(this.filtros())) params.set(clave, valor);
    try {
      const respuesta = await obtener<Resultados>(`/api/buscar?${params}`);
      if (solicitud === this.solicitud) {
        this.respuesta.set(respuesta);
        this.enlaceXml.set(`/api/buscar.xml?${params}`);
      }
    } catch (error) {
      if (solicitud === this.solicitud) {
        this.respuesta.set(null);
        this.error.set(error instanceof Error ? error.message : 'Error al buscar.');
      }
    } finally {
      if (solicitud === this.solicitud) this.buscando.set(false);
    }
  }

  async administrar(iniciar: boolean) {
    this.administrando.set(true);
    this.avisoAdmin.set('');
    try {
      if (iniciar) {
        await obtener('/api/admin/rastreo', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ semilla: this.semilla, paginas: this.paginas, profundidad: this.profundidad }),
        });
        this.avisoAdmin.set('Rastreo iniciado.');
      }
      this.trabajos.set(await obtener<Trabajo[]>('/api/admin/rastreo'));
    } catch (error) {
      this.avisoAdmin.set(error instanceof Error ? error.message : 'Error al administrar el rastreo.');
    } finally {
      this.administrando.set(false);
    }
  }

  async seleccionarPestanaAdmin(pestana: PestanaAdmin) {
    this.pestanaAdmin.set(pestana);
    if (pestana === 'documentos') await this.cargarDocumentos();
  }

  async cargarDocumentos(pagina = 1) {
    const solicitud = ++this.solicitudDocumentos;
    this.cargandoDocumentos.set(true);
    this.avisoDocumentos.set('');
    try {
      const params = new URLSearchParams({ pagina: String(pagina) });
      const resultado = await obtener<PaginaDocumentos>(`/api/admin/documentos?${params}`);
      if (solicitud === this.solicitudDocumentos) {
        this.documentosIndexados.set(resultado.documentos);
        this.totalDocumentos.set(resultado.total);
        this.paginaDocumentosActual.set(resultado.pagina);
      }
    } catch (error) {
      if (solicitud === this.solicitudDocumentos) {
        this.avisoDocumentos.set(error instanceof Error ? error.message : 'Error al cargar los documentos indexados.');
      }
    } finally {
      if (solicitud === this.solicitudDocumentos) this.cargandoDocumentos.set(false);
    }
  }

  seleccionarArchivo(event: Event) {
    this.archivo = (event.target as HTMLInputElement).files?.[0];
    this.avisoArchivo.set('');
  }

  async importar() {
    if (!this.archivo) return;
    this.importando.set(true);
    this.avisoArchivo.set('');
    const params = new URLSearchParams({
      nombre: this.archivo.name, categoria: this.categoriaArchivo, idioma: this.idiomaArchivo,
    });
    try {
      const datos = await obtener<{ titulo: string; caracteres: number }>(`/api/admin/importar?${params}`, {
        method: 'POST', body: this.archivo,
      });
      this.avisoArchivo.set(`«${datos.titulo}» indexado · ${datos.caracteres} caracteres.`);
    } catch (error) {
      this.avisoArchivo.set(error instanceof Error ? error.message : 'Error al importar el archivo.');
    } finally {
      this.importando.set(false);
    }
  }
}

bootstrapApplication(App).catch(console.error);
