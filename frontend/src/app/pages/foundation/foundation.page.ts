import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-foundation-page',
  standalone: true,
  templateUrl: './foundation.page.html',
  styleUrl: './foundation.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class FoundationPage {}
