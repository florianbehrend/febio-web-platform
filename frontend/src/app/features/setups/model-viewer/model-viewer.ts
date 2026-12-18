import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import {
  AmbientLight,
  Box3,
  Color,
  DirectionalLight,
  LineBasicMaterial,
  LineSegments,
  Material,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PerspectiveCamera,
  Quaternion,
  Raycaster,
  SRGBColorSpace,
  Scene,
  Sphere,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { Subscription } from 'rxjs';
import { ApiClient } from '../../../core/api/api-client';
import { ThemeService } from '../../../core/theme/theme.service';
import {
  Rgb,
  bodyIdForObject,
  cameraDistance,
  highlightChange,
  isClick,
  viewerColors,
} from './scene-logic';

export interface ViewerPart {
  body_id: string;
  name: string;
}

const FIELD_OF_VIEW_DEG = 40;
/** The direction the camera looks from after loading and after "Reset view". */
const HOME_DIRECTION = new Vector3(1, 0.8, 1).normalize();
/** Length of an axis of the indicator, in the units of its 64 × 64 SVG. */
const AXIS_LENGTH = 22;

/**
 * The 3D preview of a geometry (REQ-SI-024 to REQ-SI-026; research R9, ADR-008).
 *
 * The model is shown exactly as the backend wrote it: millimetres, in the axes of the CAD
 * file. The viewer never scales or rotates it; only the camera moves. Everything that needs
 * no GPU lives in `scene-logic.ts`.
 */
@Component({
  selector: 'app-model-viewer',
  imports: [MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: {
    '[attr.data-loaded]': 'loaded() ? "true" : "false"',
    '[attr.data-selected-body]': 'shownBodyId() ?? ""',
  },
  template: `
    <canvas
      #canvas
      role="img"
      [attr.aria-label]="label()"
      (pointerdown)="pointerDown($event)"
      (pointerup)="pointerUp($event)"
    ></canvas>
    <span #probe class="probe" aria-hidden="true"></span>

    @if (message(); as text) {
      <p class="message">{{ text }}</p>
    }

    @if (loaded()) {
      <svg
        #axes
        class="axes"
        viewBox="-32 -32 64 64"
        role="img"
        aria-label="Axes of the model: x, y, z"
      >
        @for (axis of axisNames; track axis) {
          <line x1="0" y1="0" x2="0" y2="0" />
          <text text-anchor="middle" dominant-baseline="central">{{ axis }}</text>
        }
      </svg>
      <button
        mat-icon-button
        type="button"
        class="reset"
        aria-label="Reset view"
        (click)="resetView()"
      >
        <mat-icon aria-hidden="true">center_focus_strong</mat-icon>
      </button>
    }
  `,
  styleUrl: './model-viewer.scss',
})
export class ModelViewer {
  /** The geometry to show, or null while the setup has none. */
  readonly geometryId = input<string | null>(null);
  /** When set with ``previewMode`` ``mesh``, load the setup mesh edge preview (REQ-ME-040). */
  readonly setupId = input<string | null>(null);
  /**
   * Changes when the mesh is regenerated or deleted so the preview reloads (REQ-ME-040).
   * Typically ``generated_at`` or another mesh identity that changes on each write.
   */
  readonly meshPreviewKey = input<string | null>(null);
  /** Geometry solids vs mesh surface edges (REQ-ME-040). */
  readonly previewMode = input<'geometry' | 'mesh'>('geometry');
  /** Body IDs hidden from the view (REQ-ME-042). */
  readonly hiddenBodyIds = input<readonly string[]>([]);
  /** The parts of the geometry; a part is the node of the model named like its `body_id`. */
  readonly parts = input<ViewerPart[]>([]);
  readonly selectedBodyId = input<string | null>(null);
  /** A click on a part (its body ID) or on empty space (null). A drag does not emit. */
  readonly bodyPicked = output<string | null>();

  private readonly api = inject(ApiClient);
  private readonly theme = inject(ThemeService);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly canvas = viewChild.required<ElementRef<HTMLCanvasElement>>('canvas');
  private readonly probe = viewChild.required<ElementRef<HTMLElement>>('probe');
  private readonly axes = viewChild<ElementRef<SVGElement>>('axes');

  protected readonly axisNames = ['x', 'y', 'z'] as const;
  protected readonly loaded = signal(false);
  /** The body that is highlighted on screen right now. */
  protected readonly shownBodyId = signal<string | null>(null);
  private readonly ready = signal(false);
  private readonly problem = signal<'none' | 'no-webgl' | 'load-failed'>('none');

  protected readonly label = computed(() => {
    const names = this.parts().map((part) => part.name);
    return this.loaded() && names.length
      ? `3D preview of the parts ${names.join(', ')}`
      : '3D preview, no geometry shown';
  });
  protected readonly message = computed(() => {
    switch (this.problem()) {
      case 'no-webgl':
        return 'The 3D preview needs WebGL, which this browser does not provide. The part list works without it.';
      case 'load-failed':
        return 'The preview could not be loaded. Reload the page to try again.';
      default:
        return this.geometryId() === null
          ? 'The 3D preview appears here once a geometry file has been processed.'
          : '';
    }
  });

  private renderer: WebGLRenderer | null = null;
  private controls: OrbitControls | null = null;
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FIELD_OF_VIEW_DEG, 1, 0.1, 1000);
  private readonly baseMaterial = new MeshStandardMaterial({ roughness: 0.75, metalness: 0.05 });
  private readonly highlightMaterial = new MeshStandardMaterial({
    roughness: 0.6,
    metalness: 0.05,
  });
  private readonly lineMaterial = new LineBasicMaterial();
  private readonly lineHighlightMaterial = new LineBasicMaterial();
  private model: Object3D | null = null;
  private bounds = new Sphere(new Vector3(), 1);
  private download: Subscription | null = null;
  private frame: number | null = null;
  private pointerStart: { x: number; y: number } | null = null;
  private destroyed = false;

  constructor() {
    const light = new DirectionalLight(0xffffff, 2.2);
    light.position.set(0.4, 0.8, 1); // travels with the camera, so the lit side faces the user
    this.camera.add(light);
    this.scene.add(this.camera, new AmbientLight(0xffffff, 1.1));

    afterNextRender(() => this.start());

    effect(() => {
      const geometryId = this.geometryId();
      const setupId = this.setupId();
      const mode = this.previewMode();
      // Re-run when the mesh binary changes after regenerate/delete (REQ-ME-040).
      this.meshPreviewKey();
      if (this.ready()) {
        untracked(() => this.load(geometryId, setupId, mode));
      }
    });
    effect(() => {
      const next = this.selectedBodyId();
      if (this.loaded()) {
        untracked(() => this.highlight(next));
      }
    });
    effect(() => {
      const hidden = this.hiddenBodyIds();
      if (this.loaded()) {
        untracked(() => this.applyVisibility(hidden));
      }
    });
    effect(() => {
      this.theme.resolvedTheme(); // the tokens change with the theme (REQ-FE-013)
      if (this.ready()) {
        untracked(() => this.applyColors());
      }
    });
    effect(() => {
      // The indicator is created when the model is shown; draw it once it exists.
      if (this.axes()) {
        this.requestRender();
      }
    });

    inject(DestroyRef).onDestroy(() => this.dispose());
  }

  protected resetView(): void {
    this.frameModel();
  }

  protected pointerDown(event: PointerEvent): void {
    this.pointerStart = { x: event.clientX, y: event.clientY };
  }

  protected pointerUp(event: PointerEvent): void {
    const start = this.pointerStart;
    this.pointerStart = null;
    if (!start || !this.model || !isClick(start, { x: event.clientX, y: event.clientY })) {
      return; // the view was turned, not clicked
    }
    const box = this.canvas().nativeElement.getBoundingClientRect();
    const point = new Vector2(
      ((event.clientX - box.left) / box.width) * 2 - 1,
      -((event.clientY - box.top) / box.height) * 2 + 1,
    );
    const raycaster = new Raycaster();
    raycaster.setFromCamera(point, this.camera);
    const hit = raycaster.intersectObject(this.model, true)[0];
    const bodyIds = new Set(this.parts().map((part) => part.body_id));
    this.bodyPicked.emit(hit ? bodyIdForObject(hit.object, bodyIds) : null);
  }

  private start(): void {
    const canvas = this.canvas().nativeElement;
    try {
      this.renderer = new WebGLRenderer({ canvas, antialias: true });
    } catch {
      this.problem.set('no-webgl');
      return;
    }
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.addEventListener('change', () => this.requestRender());

    const observer = new ResizeObserver(() => this.resize());
    observer.observe(this.host.nativeElement);
    this.stopObserving = () => observer.disconnect();

    this.resize();
    this.ready.set(true);
  }

  private stopObserving: () => void = () => undefined;

  private load(geometryId: string | null, setupId: string | null, mode: 'geometry' | 'mesh'): void {
    this.download?.unsubscribe();
    this.download = null;
    this.removeModel();
    this.problem.set('none');
    if (mode === 'mesh') {
      if (setupId === null) {
        this.requestRender();
        return;
      }
      this.download = this.api.getSetupMeshPreview(setupId).subscribe({
        next: (data) =>
          new GLTFLoader().parse(
            data,
            '',
            (gltf) => {
              if (!this.destroyed && this.setupId() === setupId && this.previewMode() === 'mesh') {
                this.show(gltf.scene);
              }
            },
            () => this.problem.set('load-failed'),
          ),
        error: () => this.problem.set('load-failed'),
      });
      return;
    }
    if (geometryId === null) {
      this.requestRender();
      return;
    }
    this.download = this.api.getGeometryPreview(geometryId).subscribe({
      next: (data) =>
        new GLTFLoader().parse(
          data,
          '',
          (gltf) => {
            if (
              !this.destroyed &&
              this.geometryId() === geometryId &&
              this.previewMode() === 'geometry'
            ) {
              this.show(gltf.scene);
            }
          },
          () => this.problem.set('load-failed'),
        ),
      error: () => this.problem.set('load-failed'),
    });
  }

  private show(model: Object3D): void {
    model.traverse((object) => {
      if (object instanceof Mesh) {
        disposeMaterial(object.material as Material | Material[]);
        object.material = this.baseMaterial;
      } else if (object instanceof LineSegments) {
        disposeMaterial(object.material as Material | Material[]);
        object.material = this.lineMaterial;
      }
    });
    this.model = model;
    this.scene.add(model);
    this.bounds = new Box3().setFromObject(model).getBoundingSphere(new Sphere());
    this.frameModel();
    this.loaded.set(true); // the selection effect highlights the selected part
    this.applyVisibility(this.hiddenBodyIds());
  }

  private removeModel(): void {
    if (this.model) {
      this.scene.remove(this.model);
      this.model.traverse((object) => {
        if (object instanceof Mesh || object instanceof LineSegments) {
          object.geometry.dispose();
        }
      });
      this.model = null;
    }
    this.loaded.set(false);
    this.shownBodyId.set(null);
  }

  private highlight(next: string | null): void {
    const present = next !== null && this.model?.getObjectByName(next) ? next : null;
    const change = highlightChange(this.shownBodyId(), present);
    this.setMaterial(change.base, this.baseMaterial, this.lineMaterial);
    this.setMaterial(change.highlight, this.highlightMaterial, this.lineHighlightMaterial);
    this.shownBodyId.set(present);
    this.requestRender();
  }

  private setMaterial(bodyIds: string[], meshMaterial: Material, lineMaterial: Material): void {
    for (const bodyId of bodyIds) {
      this.model?.getObjectByName(bodyId)?.traverse((object) => {
        if (object instanceof Mesh) {
          object.material = meshMaterial;
        } else if (object instanceof LineSegments) {
          object.material = lineMaterial;
        }
      });
    }
  }

  private applyVisibility(hidden: readonly string[]): void {
    const hide = new Set(hidden);
    this.model?.traverse((object) => {
      if (object.name && (object instanceof Mesh || object instanceof LineSegments)) {
        object.visible = !hide.has(object.name);
      }
    });
    // Also hide named group nodes used as part roots.
    for (const part of this.parts()) {
      const node = this.model?.getObjectByName(part.body_id);
      if (node) {
        node.visible = !hide.has(part.body_id);
      }
    }
    this.requestRender();
  }

  /** Put the camera where the whole model is in view. The model itself is not touched. */
  private frameModel(): void {
    if (!this.controls) {
      return;
    }
    const { center, radius } = this.bounds;
    const distance = cameraDistance(radius, FIELD_OF_VIEW_DEG, this.camera.aspect) * 1.15;
    this.camera.position.copy(center).addScaledVector(HOME_DIRECTION, distance);
    this.camera.near = distance / 100;
    this.camera.far = distance * 10 + radius;
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(center);
    this.controls.update();
    this.requestRender();
  }

  private applyColors(): void {
    const style = getComputedStyle(this.host.nativeElement);
    const probe = this.probe().nativeElement;
    const colors = viewerColors((token) => {
      if (!style.getPropertyValue(token).trim()) {
        return '';
      }
      // A token can be `light-dark(…)`; a real property gives the colour in use.
      probe.style.color = `var(${token})`;
      return getComputedStyle(probe).color;
    });
    this.scene.background = toColor(colors.background);
    this.baseMaterial.color = toColor(colors.part);
    this.highlightMaterial.color = toColor(colors.highlight);
    this.lineMaterial.color = toColor(colors.part);
    this.lineHighlightMaterial.color = toColor(colors.highlight);
    this.requestRender();
  }

  private resize(): void {
    const { clientWidth, clientHeight } = this.host.nativeElement;
    if (!this.renderer || clientWidth === 0 || clientHeight === 0) {
      return;
    }
    this.renderer.setSize(clientWidth, clientHeight, false);
    this.camera.aspect = clientWidth / clientHeight;
    this.camera.updateProjectionMatrix();
    this.requestRender();
  }

  /** Draw one frame soon. Nothing is drawn while nothing changes. */
  private requestRender(): void {
    if (this.frame === null && this.renderer && !this.destroyed) {
      this.frame = requestAnimationFrame(() => {
        this.frame = null;
        this.renderer?.render(this.scene, this.camera);
        this.drawAxes();
      });
    }
  }

  /** Turn the axes indicator the way the camera sees the model's axes (REQ-SI-026). */
  private drawAxes(): void {
    const svg = this.axes()?.nativeElement;
    if (!svg) {
      return;
    }
    const toView = new Quaternion().copy(this.camera.quaternion).invert();
    const lines = svg.querySelectorAll('line');
    const labels = svg.querySelectorAll('text');
    [new Vector3(1, 0, 0), new Vector3(0, 1, 0), new Vector3(0, 0, 1)].forEach((axis, i) => {
      const seen = axis.applyQuaternion(toView);
      const x = seen.x * AXIS_LENGTH;
      const y = -seen.y * AXIS_LENGTH; // SVG y points down
      lines[i].setAttribute('x2', x.toFixed(2));
      lines[i].setAttribute('y2', y.toFixed(2));
      labels[i].setAttribute('x', (x * 1.3).toFixed(2));
      labels[i].setAttribute('y', (y * 1.3).toFixed(2));
    });
  }

  private dispose(): void {
    this.destroyed = true;
    this.download?.unsubscribe();
    this.stopObserving();
    if (this.frame !== null) {
      cancelAnimationFrame(this.frame);
    }
    this.removeModel();
    this.controls?.dispose();
    this.baseMaterial.dispose();
    this.highlightMaterial.dispose();
    this.lineMaterial.dispose();
    this.lineHighlightMaterial.dispose();
    this.renderer?.dispose();
    this.renderer?.forceContextLoss();
  }
}

function toColor([r, g, b]: Rgb): Color {
  return new Color().setRGB(r, g, b, SRGBColorSpace);
}

function disposeMaterial(material: Material | Material[]): void {
  for (const one of Array.isArray(material) ? material : [material]) {
    one.dispose();
  }
}
