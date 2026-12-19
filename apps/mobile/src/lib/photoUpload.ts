/**
 * Taking, shrinking and uploading a meal photo (INC-03 task 1). The photo goes from the phone straight to private
 * object storage through a short-lived signed link; it never passes through the API or its logs.
 */
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as ImagePicker from 'expo-image-picker';

export const MAX_SIDE = 1600;

export type PickResult = { uri: string; width: number; height: number } | { denied: true } | null;

/** Camera or photo library. Returns null when the user cancels, { denied } when permission was refused. */
export async function pickPhoto(source: 'camera' | 'library'): Promise<PickResult> {
  if (source === 'camera') {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return { denied: true };
  }
  const options: ImagePicker.ImagePickerOptions = { mediaTypes: ['images'], quality: 1, exif: false };
  const result =
    source === 'camera'
      ? await ImagePicker.launchCameraAsync(options)
      : await ImagePicker.launchImageLibraryAsync(options);
  if (result.canceled || !result.assets[0]) return null;
  const a = result.assets[0];
  return { uri: a.uri, width: a.width, height: a.height };
}

/** Longest side at most 1600 px, JPEG at 80 %: usually 200–500 KB. Metadata such as location is not kept. */
export async function preparePhoto(uri: string, width?: number, height?: number): Promise<string> {
  const ctx = ImageManipulator.manipulate(uri);
  if (width && height && Math.max(width, height) > MAX_SIDE) {
    ctx.resize(width >= height ? { width: MAX_SIDE } : { height: MAX_SIDE }); // never enlarged
  }
  const image = await ctx.renderAsync();
  const saved = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.8 });
  return saved.uri;
}

/** PUT the JPEG to the signed link. Throws a plain message on failure. */
export async function uploadPhoto(uploadUrl: string, uri: string): Promise<void> {
  const blob = await (await fetch(uri)).blob();
  const r = await fetch(uploadUrl, { method: 'PUT', headers: { 'Content-Type': 'image/jpeg' }, body: blob });
  if (!r.ok) throw new Error('The photo could not be uploaded. Check the connection and try again.');
}
