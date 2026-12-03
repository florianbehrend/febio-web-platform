import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { AuthService } from '../auth.service';
import { SIGN_IN_URL } from '../return-url';

/** The signed-in account in the toolbar, with "Change password" and "Sign out" (REQ-AU-033). */
@Component({
  selector: 'app-account-menu',
  imports: [RouterLink, MatButtonModule, MatIconModule, MatMenuModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (auth.account(); as account) {
      <button mat-button type="button" [matMenuTriggerFor]="menu">
        <mat-icon aria-hidden="true">account_circle</mat-icon>
        {{ account.display_name }}
      </button>
      <mat-menu #menu="matMenu" xPosition="before">
        <a mat-menu-item routerLink="/account/password">
          <mat-icon aria-hidden="true">key</mat-icon>
          <span>Change password</span>
        </a>
        <button mat-menu-item type="button" (click)="signOut()">
          <mat-icon aria-hidden="true">logout</mat-icon>
          <span>Sign out</span>
        </button>
      </mat-menu>
    }
  `,
})
export class AccountMenu {
  protected readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  async signOut(): Promise<void> {
    await this.auth.signOut();
    await this.router.navigateByUrl(SIGN_IN_URL);
  }
}
